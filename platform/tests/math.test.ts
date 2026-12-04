import {test} from 'node:test';
import assert from 'node:assert/strict';
import {alignForecast,replicas,change} from '../lib/math.ts';
test('forecasts align to target time, not scrape time',()=>{
 const rows=alignForecast([[1500,'620']],[[1200,'0.575'],[1260,'0.575']],[[1200,'1200'],[1260,'1200']]);
 assert.deepEqual(rows,[{time:1500,actual:620,predicted:575,issued:1200}]);
});
test('reject invalid and stale observations',()=>{assert.deepEqual(alignForecast([],[[1500,'1'],[1501,'NaN'],[1502,'-1']],[[1500,'1200'],[1501,'1500'],[1502,'1500']]),[]);});
test('replica calculation and bounds',()=>{assert.equal(replicas(575),6);assert.equal(replicas(0),2);assert.equal(replicas(1500),8);assert.equal(replicas(null),null);assert.equal(replicas(200,0),null);});
test('benchmark percentage change',()=>{assert.equal(change(100,70),-30);assert.equal(change(0,10),null);assert.equal(change(null,10),null);});
