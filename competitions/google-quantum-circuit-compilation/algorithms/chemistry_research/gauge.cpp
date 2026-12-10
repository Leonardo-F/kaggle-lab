// The V3.3 and V3.6 pairwise channel gauge share this implementation.
#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <random>
#include <utility>
#include <vector>

namespace {

double squared_column_weight(const double* values, int ensembles, int rows, int channels) {
    double total = 0;
    for (int r = 0; r < ensembles; ++r) {
        const double* block = values + static_cast<std::size_t>(r) * rows * channels;
        for (int c = 0; c < channels; ++c) {
            double l1 = 0;
            for (int b = 0; b < rows; ++b) {
                l1 += std::abs(block[static_cast<std::size_t>(b) * channels + c]);
            }
            total += l1 * l1 / 4;
        }
    }
    return total;
}

double select_rotation(const std::vector<double>& x, const std::vector<double>& y,
                       double half_pi) {
    double x_l1 = 0;
    double y_l1 = 0;
    std::vector<double> breakpoints{0, half_pi};
    for (std::size_t b = 0; b < x.size(); ++b) {
        x_l1 += std::abs(x[b]);
        y_l1 += std::abs(y[b]);
        if (x[b] != 0 || y[b] != 0) {
            double angle = std::fmod(std::atan2(-x[b], y[b]), half_pi);
            if (angle < 0) {
                angle += half_pi;
            }
            breakpoints.push_back(angle);
        }
    }
    std::sort(breakpoints.begin(), breakpoints.end());

    double best = x_l1 * x_l1 + y_l1 * y_l1;
    double theta = 0;
    auto consider = [&](double angle) {
        const double cosine = std::cos(angle);
        const double sine = std::sin(angle);
        double u = 0;
        double v = 0;
        for (std::size_t b = 0; b < x.size(); ++b) {
            u += std::abs(cosine * x[b] + sine * y[b]);
            v += std::abs(-sine * x[b] + cosine * y[b]);
        }
        const double candidate = u * u + v * v;
        if (candidate < best - 1e-14 * std::max(1., best)) {
            best = candidate;
            theta = angle;
        }
    };
    for (std::size_t k = 0; k + 1 < breakpoints.size(); ++k) {
        const double low = breakpoints[k];
        const double high = breakpoints[k + 1];
        consider(low);
        if (high - low < 1e-14) {
            continue;
        }

        // Both column norms are linear in cos/sin between their zeros.
        const double middle = (high + low) / 2;
        const double cosine = std::cos(middle);
        const double sine = std::sin(middle);
        double a = 0;
        double b = 0;
        double d = 0;
        double e = 0;
        for (std::size_t row = 0; row < x.size(); ++row) {
            const double left = cosine * x[row] + sine * y[row] >= 0 ? 1 : -1;
            const double right = -sine * x[row] + cosine * y[row] >= 0 ? 1 : -1;
            a += left * x[row];
            b += left * y[row];
            d += right * y[row];
            e -= right * x[row];
        }
        const double u = (a * a + d * d - b * b - e * e) / 2;
        const double v = a * b + d * e;
        const double pi = 2 * half_pi;
        double stationary = (std::atan2(v, u) + pi) / 2;
        if (stationary >= pi) {
            stationary -= pi;
        }
        if (stationary > low && stationary < high) {
            consider(stationary);
        }
    }
    return theta;
}

}  // namespace

extern "C" int optimize_channel_gauge(double* values, int ensembles, int rows, int channels,
                                     int sweeps, std::uint64_t seed, double* history) {
    std::mt19937_64 random(seed);
    const double half_pi = std::acos(-1.0) / 2;
    std::vector<std::pair<int, int>> pairs;
    for (int i = 0; i < channels; ++i) {
        for (int j = i + 1; j < channels; ++j) {
            pairs.emplace_back(i, j);
        }
    }
    std::vector<double> x(rows);
    std::vector<double> y(rows);
    history[0] = squared_column_weight(values, ensembles, rows, channels);
    int accepted = 0;
    for (int sweep = 0; sweep < sweeps; ++sweep) {
        for (int r = 0; r < ensembles; ++r) {
            std::shuffle(pairs.begin(), pairs.end(), random);
            double* block = values + static_cast<std::size_t>(r) * rows * channels;
            for (const auto& [i, j] : pairs) {
                for (int b = 0; b < rows; ++b) {
                    const double* row = block + static_cast<std::size_t>(b) * channels;
                    x[b] = row[i];
                    y[b] = row[j];
                }
                const double angle = select_rotation(x, y, half_pi);
                if (angle == 0) {
                    continue;
                }

                const double cosine = std::cos(angle);
                const double sine = std::sin(angle);
                for (int b = 0; b < rows; ++b) {
                    double* row = block + static_cast<std::size_t>(b) * channels;
                    row[i] = cosine * x[b] + sine * y[b];
                    row[j] = -sine * x[b] + cosine * y[b];
                }
                ++accepted;
            }
        }
        history[sweep + 1] = squared_column_weight(values, ensembles, rows, channels);
    }
    return accepted;
}
