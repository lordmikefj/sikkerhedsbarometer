// Kør: npm i world-atlas@2 topojson-client@3 topojson-simplify@3 d3-geo@3 && node kort.mjs ../barometer/map.json
// Kortgeometri fra Natural Earth (public domain) -> færdige SVG-stier. Krim tegnes som en del af Ukraine.
import fs from 'fs';import {geoConicEqualArea,geoPath,geoCentroid,geoAzimuthalEqualArea} from 'd3-geo';import * as T from 'topojson-client';import {presimplify,simplify} from 'topojson-simplify';
const t=simplify(presimplify(JSON.parse(fs.readFileSync('node_modules/world-atlas/countries-50m.json'))),0.012),o=t.objects.countries,g=n=>o.geometries.find(x=>x.properties.name===n);
const ru=g('Russia'),ua=g('Ukraine');const polys=ru.type==='MultiPolygon'?ru.arcs:[ru.arcs];
const isK=a=>{const c=geoCentroid(T.feature(t,{type:'Polygon',arcs:a}));return c[0]>32&&c[0]<37&&c[1]>44&&c[1]<46.5};
const k=polys.filter(isK);console.log('Krim-polygoner flyttet fra Rusland:',k.length);ru.arcs=polys.filter(a=>!isK(a));ua.arcs=[...(ua.type==='MultiPolygon'?ua.arcs:[ua.arcs]),...k];ua.type='MultiPolygon';
const W=400,H=430,pr=geoConicEqualArea().parallels([50,66]).rotate([-17,0]).fitExtent([[8,8],[W-8,H-8]],{type:'MultiPoint',coordinates:[[-6,56],[4,71],[31,71.3],[40.5,49],[33,44.3],[8,46.5],[-7,62]]}).clipExtent([[-5,-5],[W+5,H+5]]);
const p=geoPath(pr).digits(1),f=n=>T.feature(t,g(n)),merge=l=>T.merge(t,l.map(g));
const D=['Denmark','Faeroe Is.'],N=['Norway','Sweden','Finland','Estonia','Latvia','Lithuania','Poland'];
const have=o.geometries.map(x=>x.properties.name);for(const n of [...D,...N,'Greenland','Iceland','Belarus'])if(!have.includes(n))console.log('MANGLER',n);
const small=d=>d.split(/(?=M)/).filter(s=>{const q=(s.match(/-?[\d.]+/g)||[]).map(Number);const xs=q.filter((_,i)=>i%2==0),ys=q.filter((_,i)=>i%2);return (Math.max(...xs)-Math.min(...xs))+(Math.max(...ys)-Math.min(...ys))>2.2}).join('');
const zone=new Set([...D,...N,'Ukraine','Greenland','Iceland']);
const rest=o.geometries.filter(x=>!zone.has(x.properties.name));
const line=T.mesh(t,o,(a,b)=>{const E=['Russia','Belarus'],A=a.properties.name,B=b.properties.name;return (E.includes(A)&&N.includes(B))||(E.includes(B)&&N.includes(A))});
const iw=112,ih=128,ip=geoAzimuthalEqualArea().rotate([38,-72]).fitExtent([[6,6],[iw-6,ih-6]],{type:'FeatureCollection',features:[f('Greenland'),f('Iceland')]}),q=geoPath(ip).digits(1);
const pt=(a,b)=>pr([a,b]).map(v=>+v.toFixed(1));
const out={w:W,h:H,land:small(p(T.merge(t,rest))),grs:p(T.mesh(t,o,(a,b)=>a!==b&&!zone.has(a.properties.name)&&!zone.has(b.properties.name))),dk:small(p(merge(D))),nord:small(p(merge(N))),nordgr:p(T.mesh(t,o,(a,b)=>a!==b&&N.includes(a.properties.name)&&N.includes(b.properties.name))),ukr:small(p(f('Ukraine'))),nato:p(line),
 inset:{w:iw,h:ih,dk:small(q(f('Greenland'))),nord:small(q(f('Iceland')))},pt:{dk:pt(9.5,56),nord:pt(16,62.5),ukr:pt(31,49),nato:pt(28,57.5),ru:pt(36,57),faero:pt(-7,62),kiev:pt(30.5,50.4)}};
fs.writeFileSync(process.argv[2],JSON.stringify(out));console.log(JSON.stringify(out).length,out.pt);
