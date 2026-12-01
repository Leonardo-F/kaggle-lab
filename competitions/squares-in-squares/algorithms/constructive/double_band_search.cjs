/* Seeded width, angle and overlap trials for the shared browser constructors. */
'use strict';
const fs = require('node:fs');
const core = require('../../simulator/packing-core.js');
const bands = require('../../simulator/bands.js');

function scan(k, trials) {
  const results = [];
  for (const {fraction, a, b, overlap, angles} of trials) {
    const bottom = bands.scanRectangle(k + fraction, b + fraction, angles, 12);
    const left = bands.scanRectangle(k - b, a + fraction, angles, 12);
    const recipes = [
      ['double-band', (k - a) * (k - b) + bottom.count + left.count,
        [k, fraction, a, b, bottom.witness, left.witness]],
    ];
    if (overlap) {
      const joined = bands.searchSeam(k, fraction, a, b, overlap, angles, angles, 12, 6);
      recipes.push(['seam-matching', joined.count, joined.recipe]);
    }
    for (const [method, count, recipe] of recipes) {
      if (count <= k * k || !recipe) continue;
      const tiles = bands.construct(recipe);
      if (tiles.length !== count || !core.evaluate(tiles).valid) continue;
      results.push({method, recipe, tiles: tiles.map(({x,y,angle}) => [x,y,angle])});
    }
  }
  return results;
}

if (require.main === module) {
  const {k, trials} = JSON.parse(fs.readFileSync(0, 'utf8'));
  console.log(JSON.stringify(scan(k, trials)));
}

module.exports = {scan};
