"""Inject one frozen selection mechanism into the explicit-right shadow."""
from pathlib import Path
import shutil
from build import edit,HERE,CONSTRUCTORS

def patch(shadow):
    shutil.copy(HERE/"cone.hpp",shadow/"cone.hpp")
    b=shadow/"beam.hpp"
    edit(b,'#include "shelf.hpp"','#include "shelf.hpp"\n#include "cone.hpp"')
    edit(b,'    double price(const Graph& g) const {','    cone_count::Selector selector;\n\n    double price(const Graph& g) const {')
    # Keep original noise, pruning and incumbent updates exactly in place. Every
    # legal scored candidate is offered, before moving the original winner.
    edit(b,'        double score = price(g) + rng.unit() * noise;',
           '        double score = price(g) + rng.unit() * noise;\n        selector.observe(g);')
    edit(b,'    Graph solve(I x) {',
           '    void prepare_cone(const Puzzle& p,const Graph& prefix,I target,bool hint) {selector.prepare(p,prefix,target,hint);}\n'
           '    Graph choose_cone(const Graph& old) const {return selector.choose(old);}\n    Graph solve(I x) {')
    edit(b,'            if (todo.empty()) for (I t : p.targets)',
           '            bool hint_phase=!todo.empty();\n            if (todo.empty()) for (I t : p.targets)')
    edit(b,'                Graph plan = engine.solve(t);',
           '                engine.prepare_cone(p,g,t,hint_phase);\n                Graph plan = engine.solve(t);')
    edit(b,'            if (chosen.empty()) binary(selected);',
           '            if(shortlist!=1)throw logic_error("prototype expects shortlist=1");\n'
           '            if(!chosen.empty())chosen=engine.choose_cone(chosen);\n'
           '            if (chosen.empty()) binary(selected);')
    p=shadow/"refine.hpp"
    edit(p,'            if (todo.empty()) for (I t:ahead)',
           '            bool hint_phase=!todo.empty();\n            if (todo.empty()) for (I t:ahead)')
    edit(p,'                Graph g=engine.solve(t);',
           '                engine.prepare_cone(p,b.g,t,hint_phase);\n                Graph g=engine.solve(t);')
    edit(p,'            if (chosen.empty()) b.binary(selected);',
           '            if(b.shortlist!=1)throw logic_error("prototype expects shortlist=1");\n'
           '            if(!chosen.empty())chosen=engine.choose_cone(chosen);\n'
           '            if (chosen.empty()) b.binary(selected);')
    for tool,(_,_,_,_,loop,_) in CONSTRUCTORS.items():
        edit(shadow/(tool+".cpp"),loop,loop+'\n        cone_count::begin(j);')
