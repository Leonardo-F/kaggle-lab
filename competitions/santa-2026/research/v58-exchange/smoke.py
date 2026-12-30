"""Exercise strict wins, ties and malformed inputs on a synthetic 48-register task."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from archive import as_csv, dual, put, rows, strict


def main(arms):
    tools = Path("experiments/v58-tools")
    env = dict(os.environ, DYLD_LIBRARY_PATH=str(tools.absolute()), LD_LIBRARY_PATH=str(tools.absolute()))
    with tempfile.TemporaryDirectory(dir="experiments") as d:
        folder = Path(d)
        k = "case_01"
        p = folder/"p.csv"
        put(p, as_csv([[k, '[2,3]', '[31]', 100, 48]],
                      ['id', 'starting_values', 'targets', 'value_limit', 'registers']))
        put(folder/"ids", k+'\n')
        raw = '[["+",0,1,2],["+",2,0,3],["*",3,1,4],["+",4,1,5],["+",5,3,6]]'
        src = folder/"in.csv"
        put(src, as_csv([(k,raw)]))
        assert dual(src,p)[0]['score']==5
        program, sources = rows(src), {k:'base'}
        strict(program, sources, {k:json.dumps(json.loads(raw))}, 'tie')
        assert sources[k]=='base' and program[k]==raw
        bad = folder/"bad.csv"
        put(bad, as_csv([(k,raw),(k,raw)]))
        try:
            rows(bad)
        except ValueError:
            pass
        else:
            raise AssertionError("duplicate accepted")
        for arm in arms:
            out = folder/(arm+'.csv')
            subprocess.run([tools/arm, '--puzzles', p, '--in-csv', src, '--ids-file', folder/'ids',
                            '--out-csv', out, '--time', '0.1', '--seed', '1'], env=env, check=True)
            result = dual(out,p)[0]
            if not result['score'] < 5:
                raise AssertionError((arm,result))
            print(arm,result['score'])


if __name__ == '__main__':
    main(sys.argv[1:] or ['exchange','meet'])
