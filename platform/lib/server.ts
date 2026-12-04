import 'server-only';
import {empty,type Snapshot,type Model,type Build,type Benchmark,type ReplicaPoint} from './types';
import {demo} from './demo';
import {alignForecast} from './math';

// Upstream response shapes are checked at the point of use. No client-provided URLs.
type Dict = Record<string, any>;
type Series = {metric:Record<string,string>;value?:[number,string];values?:[number,string][]};
const env=(key:string, fallback='')=>process.env[key]?.trim()||fallback;
const base=(key:string,fallback='')=>env(key,fallback).replace(/\/+$/,'');
const prom=()=>base('PROMETHEUS_URL','http://127.0.0.1:9090');
const ml=()=>base('MLFLOW_URL','http://192.168.56.10:5000');
const jenkins=()=>base('JENKINS_URL','http://192.168.56.10:8080');
const prediction=()=>base('PREDICTION_URL','http://127.0.0.1:8003');
const kube=()=>base('KUBE_API_URL');
const jheaders=()=>env('JENKINS_USER')&&env('JENKINS_API_TOKEN')?{Authorization:'Basic '+Buffer.from(env('JENKINS_USER')+':'+env('JENKINS_API_TOKEN')).toString('base64')}:{};
const kheaders=()=>env('KUBE_API_TOKEN')?{Authorization:'Bearer '+env('KUBE_API_TOKEN')}:{};
async function get(url:string, headers:HeadersInit={}, text=false):Promise<any>{
 const r=await fetch(url,{headers,cache:'no-store',signal:AbortSignal.timeout(6000),redirect:'error'});
 if(!r.ok) throw new Error(`HTTP ${r.status}`);
 return text?r.text():r.json();
}
const finite=(v:unknown):number|null=>v===null||v===undefined||v===''||!Number.isFinite(Number(v))?null:Number(v);
const params=(v:Record<string,string|number>)=>new URLSearchParams(Object.entries(v).map(([k,x])=>[k,String(x)])).toString();
const container='namespace="workloads",pod=~"kubescale-workload-.*",container!="",container!="POD"';
const workload='namespace="workloads",deployment="kubescale-workload"';
const service='namespace="workloads",service="kubescale-workload"';
const fc='namespace="ml-serving",service="kubescale-prediction",endpoint="forecast"';
const valid=`kubescale_forecast_valid{${fc}} == 1`;
const source=`kubescale_forecast_timestamp_seconds{${fc}}`;
const matching='on(namespace,pod,instance,service,endpoint)';
const freshness=`(${source} <= time()) and ${matching} (time() - ${source} <= 120)`;
const gate=`and ${matching} (${valid}) and ${matching} (${freshness}) and ${matching} (up{${fc}} == 1)`;
const forecast=`max(kubescale_predicted_cpu_cores{${fc}} ${gate})`;
const forecastSource=`max(${source} ${gate})`;
const cpu=`1000 * sum(rate(container_cpu_usage_seconds_total{${container}}[2m]))`;
const ready=`sum(kube_deployment_status_replicas_available{${workload}})`;
const desired=`sum(kube_deployment_spec_replicas{${workload}})`;
async function pq(query:string, range=false):Promise<Series[]>{
 const end=Math.floor(Date.now()/60000)*60;
 const q=range?{query,start:end-1800,end,step:60}:{query};
 const d=await get(`${prom()}/api/v1/${range?'query_range':'query'}?${params(q as Record<string,string|number>)}`);
 if(d.status!=='success'||!Array.isArray(d.data?.result)) throw new Error('Invalid Prometheus response');
 return d.data.result;
}
async function val(q:string){return finite((await pq(q))[0]?.value?.[1]);}
async function history(q:string){return (await pq(q,true))[0]?.values||[];}
async function prometheus(s:Snapshot){
 const defs:[string,string,string,number?][]=[
 ['Actual CPU',cpu,'mCPU'],['Predicted CPU',forecast,'mCPU',1000],['Ready replicas',ready,'Pods'],
 ['Request rate',`sum(rate(kubescale_compute_requests_total{${service}}[2m]))`,'req/s'],
 ['Memory',`sum(container_memory_working_set_bytes{${container}})/1048576`,'MiB'],
 ['CPU throttling',`100*sum(rate(container_cpu_cfs_throttled_periods_total{${container}}[2m]))/sum(rate(container_cpu_cfs_periods_total{${container}}[2m]))`,'%'],
 ['Forecast age',`time() - ${forecastSource}`,'s'],['Forecast valid',`max(kubescale_forecast_valid{${fc}} and ${matching} (up{${fc}} == 1))`,''],
 ['P95 latency',`1000*histogram_quantile(0.95,sum by(le)(rate(kubescale_compute_duration_seconds_bucket{${service}}[2m])))`,'ms']];
 let errors=0;
 s.metrics=await Promise.all(defs.map(async ([label,q,unit,mult=1])=>{try{const v=await val(q);return {label,value:v===null?null:v*mult,unit};}catch{errors++;return {label,value:null,unit,detail:'Query unavailable'};}}));
 const hist=await Promise.allSettled([history(cpu),history(forecast),history(forecastSource),history(ready),history(desired)]);
 const h=(i:number):[number,string][]=>hist[i].status==='fulfilled'?hist[i].value:[];
 s.cpu=alignForecast(h(0),h(1),h(2));
 const ds=new Map(h(4).map(([t,v])=>[t,Number(v)]));
 s.replicas=h(3).flatMap(([time,v])=>Number.isFinite(Number(v))&&Number.isFinite(ds.get(time))?[{time,ready:Number(v),desired:ds.get(time)!}]:[]);
 errors+=hist.filter(x=>x.status==='rejected').length;
 try{const a=await get(`${prom()}/api/v1/alerts`);s.alerts=(a.data?.alerts||[]).filter((x:Dict)=>x.state==='firing').map((x:Dict)=>({name:String(x.labels?.alertname||'Alert'),severity:String(x.labels?.severity||'unknown'),state:String(x.state)}));}catch{errors++;}
 if(errors>=defs.length+hist.length) throw new Error('Prometheus queries unavailable');
 return errors?`${errors} query(s) unavailable`:undefined;
}
async function kubernetes(s:Snapshot){
 if(!kube()){
   const [nodes,conditions,pods,hpaCurrent,hpaDesired,hpaMin,hpaMax]=await Promise.all([pq('kube_node_info'),pq('kube_node_status_condition{condition="Ready",status="true"}'),pq('kube_pod_info{namespace=~"workloads|ml-serving|monitoring"}'),pq('kube_horizontalpodautoscaler_status_current_replicas{namespace="workloads"}'),pq('kube_horizontalpodautoscaler_status_desired_replicas{namespace="workloads"}'),pq('kube_horizontalpodautoscaler_spec_min_replicas{namespace="workloads"}'),pq('kube_horizontalpodautoscaler_spec_max_replicas{namespace="workloads"}')]);
   const states=new Map(conditions.map(x=>[x.metric.node,x.value?.[1]]));
   s.nodes=nodes.map(x=>({name:x.metric.node,ready:states.get(x.metric.node)==='1'?'Ready':states.has(x.metric.node)?'Not ready':'Unknown',cpu:'—',memory:'—',address:x.metric.internal_ip||'—'}));
   s.pods=pods.map(x=>({name:x.metric.pod,namespace:x.metric.namespace,node:x.metric.node||'—',phase:'Unknown',restarts:-1}));
   if(hpaCurrent.length===1&&hpaMin.length===1&&hpaMax.length===1){s.hpa={mode:'Unknown (API not configured)',current:finite(hpaCurrent[0].value?.[1]),desired:finite(hpaDesired[0]?.value?.[1]),min:Number(hpaMin[0].value?.[1]),max:Number(hpaMax[0].value?.[1]),target:null,conditions:[]};}
   return 'Prometheus inventory only; configure KUBE_API_URL for HPA spec, events and Pod status.';
 }
 const g=(path:string)=>get(kube()+path,kheaders() as HeadersInit);
 const [nodes,pods,hpas,events]=await Promise.all([g('/api/v1/nodes'),Promise.all(['workloads','ml-serving','monitoring'].map(n=>g(`/api/v1/namespaces/${n}/pods`))),g('/apis/autoscaling/v2/namespaces/workloads/horizontalpodautoscalers'),g('/api/v1/namespaces/workloads/events')]);
 s.nodes=(nodes.items||[]).map((n:Dict)=>({name:n.metadata.name,ready:n.status.conditions?.find((c:Dict)=>c.type==='Ready')?.status==='True'?'Ready':'Not ready',cpu:n.status.allocatable?.cpu||'—',memory:n.status.allocatable?.memory||'—',address:n.status.addresses?.find((a:Dict)=>a.type==='InternalIP')?.address||'—'}));
 s.pods=pods.flatMap(p=>(p.items||[]).map((x:Dict)=>({name:x.metadata.name,namespace:x.metadata.namespace,node:x.spec.nodeName||'Pending',phase:x.status.phase||'Unknown',restarts:(x.status.containerStatuses||[]).reduce((sum:number,c:Dict)=>sum+Number(c.restartCount||0),0)})));
 const matches=(hpas.items||[]).filter((x:Dict)=>x.spec.scaleTargetRef?.kind==='Deployment'&&x.spec.scaleTargetRef?.name==='kubescale-workload');
 if(matches.length===1){const h=matches[0],m=h.spec.metrics||[],external=m.find((x:Dict)=>x.type==='External'),q=external?.external?.target?.averageValue; const target=typeof q==='string'&&q.endsWith('m')?finite(q.slice(0,-1)):finite(q)!==null?Number(q)*1000:null; s.hpa={mode:h.spec.minReplicas===h.spec.maxReplicas?'static':external?'hybrid':'reactive',current:finite(h.status?.currentReplicas),desired:finite(h.status?.desiredReplicas),min:h.spec.minReplicas,max:h.spec.maxReplicas,target,conditions:(h.status?.conditions||[]).map((c:Dict)=>({type:c.type,status:c.status,reason:c.reason||''}))};}
 s.events=(events.items||[]).filter((e:Dict)=>e.involvedObject?.kind==='HorizontalPodAutoscaler').map((e:Dict)=>({time:e.lastTimestamp||e.eventTime||e.metadata.creationTimestamp,reason:e.reason||'',message:e.message||''})).sort((a:Dict,b:Dict)=>String(b.time).localeCompare(String(a.time))).slice(0,20);
 return matches.length>1?'Multiple HPAs target the workload; no decision displayed.':undefined;
}
async function models(s:Snapshot){
 const registry=await get(`${ml()}/api/2.0/mlflow/registered-models/search?max_results=100`);
 const names=['kubescale-alibaba-cpu-forecaster','kubescale-kubernetes-cpu-forecaster'];
 const results=await Promise.allSettled((registry.registered_models||[]).filter((r:Dict)=>names.includes(r.name)).map(async(r:Dict)=>{
  const d=await get(`${ml()}/api/2.0/mlflow/model-versions/search?${params({filter:`name = '${r.name}'`,max_results:100})}`);
  const versions:Dict[]=d.model_versions||[];
  const aliases:Dict[]=Array.isArray(r.aliases)?r.aliases:[];
  return Promise.all(versions.map(async(v):Promise<Model>=>{
   let run:Dict={};if(v.run_id){try{run=(await get(`${ml()}/api/2.0/mlflow/runs/get?${params({run_id:v.run_id})}`)).run?.data||{};}catch{/* model metadata remains available */}}
   const toObj=(a:Dict[]=[])=>Object.fromEntries(a.map(x=>[x.key,x.value]));
   return {name:r.name,alias:aliases.filter(a=>String(a.version)===String(v.version)).map(a=>a.alias).join(', ')||(v.aliases||[]).join(', ')||'—',version:String(v.version),status:v.status||'Unknown',runId:v.run_id,metrics:toObj(run.metrics),params:toObj(run.params),tags:toObj(v.tags)};
  }));
 }));
 s.models=results.flatMap(r=>r.status==='fulfilled'?r.value:[]);
 return results.some(r=>r.status==='rejected')?'Some version details unavailable':undefined;
}
async function serving(s:Snapshot){const m=await get(`${prediction()}/model`);if(!m.model_name||!Array.isArray(m.features))throw new Error('Unexpected prediction metadata');s.serving={name:m.model_name,version:String(m.model_version),alias:m.loaded_from_alias,unit:m.unit,features:m.features,horizon:m.horizon_minutes};}
const jobs=['KubeScale-AI-Pipeline','KubeScale-AI-CT','KubeScale-AI-Benchmark'];
async function builds(s:Snapshot){
 const responses=await Promise.allSettled(jobs.map(async job=>{const d=await get(`${jenkins()}/job/${job}/api/json?${params({tree:'builds[number,result,building,duration,timestamp,url]{0,8}'})}`,jheaders() as HeadersInit);return (d.builds||[]).map((b:Dict):Build=>({job,number:b.number,result:b.building?'RUNNING':b.result||'UNKNOWN',duration:b.duration,timestamp:b.timestamp,url:`${jenkins()}/job/${job}/${b.number}/`}));}));
 s.builds=responses.flatMap(r=>r.status==='fulfilled'?r.value:[]);
 if(responses.every(r=>r.status==='rejected'))throw new Error('Jenkins jobs unavailable');
 return responses.some(r=>r.status==='rejected')?'Some jobs unavailable':undefined;
}
// Artifact paths are fixed by the benchmark pipeline. Do not follow arbitrary URLs.
function parseReplicas(text:string):ReplicaPoint[]{const lines=text.trim().split(/\r?\n/),head=lines.shift()?.split(',')||[];const idx=(n:string)=>head.indexOf(n);return lines.flatMap(l=>{const a=l.split(','),time=finite(a[idx('elapsed_seconds')]),ready=finite(a[idx('ready_replicas')]),desired=finite(a[idx('desired_replicas')]);return time===null||ready===null||desired===null?[]:[{time,ready,desired}];});}
const numericKeys=['requests','failures','error_rate_percent','average_latency_ms','p95_ms','p99_ms','requests_per_second','initial_replicas','max_ready_replicas','average_ready_replicas','ready_pod_minutes','observed_duration_seconds','external_metric_samples'];
async function benchmarks(s:Snapshot){
 const job=`${jenkins()}/job/KubeScale-AI-Benchmark`;
 const b=await get(`${job}/lastCompletedBuild/api/json?${params({tree:'number,result,artifacts[relativePath]'})}`,jheaders() as HeadersInit);
 s.benchmarkBuild=b.number;s.benchmarkResult=b.result;
 const prefix=`reports/benchmark/${b.number}`;
 const paths=new Set((b.artifacts||[]).map((a:Dict)=>a.relativePath));
 if(!paths.has(`${prefix}/comparison.json`))return 'No comparison artifact in latest completed build';
 const data=await get(`${job}/${b.number}/artifact/${prefix}/comparison.json`,jheaders() as HeadersInit);
 if(!Array.isArray(data)||!data.every(x=>['static','reactive','hybrid'].includes(x.mode)&&numericKeys.every(k=>typeof x[k]==='number'&&Number.isFinite(x[k]))))throw new Error('Invalid benchmark comparison artifact');
 s.benchmarks=data as Benchmark[];
 await Promise.all(s.benchmarks.map(async bmk=>{const path=`${prefix}/${bmk.mode}/replicas.csv`;if(paths.has(path)){try{s.benchmarkReplicas[bmk.mode]=parseReplicas(await get(`${job}/${b.number}/artifact/${path}`,jheaders() as HeadersInit,true));}catch{/* comparison remains available */}}}));
 return b.result!=='SUCCESS'||!s.benchmarks.some(x=>x.mode==='hybrid')||!s.benchmarks.some(x=>x.mode==='reactive')?'Incomplete or unsuccessful build; do not treat as final comparison':undefined;
}
const sections:Record<string,string[]>={overview:['Prometheus','Kubernetes','Prediction API','Jenkins'],infrastructure:['Prometheus','Kubernetes'],autoscaling:['Prometheus','Kubernetes','Prediction API'],models:['MLflow','Prediction API'],pipelines:['Jenkins'],benchmarks:['Benchmark artifacts','Jenkins'],architecture:[]};
export const sectionNames=Object.keys(sections);
const tasks:Record<string,(s:Snapshot)=>Promise<string|undefined|void>>={'Prometheus':prometheus,'Kubernetes':kubernetes,'MLflow':models,'Prediction API':serving,'Jenkins':builds,'Benchmark artifacts':benchmarks};
const cache=new Map<string,{at:number;promise:Promise<Snapshot>}>();
export async function snapshot(section:string):Promise<Snapshot>{
 if(env('PLATFORM_MODE','demo')!=='live')return demo();
 const old=cache.get(section);if(old&&Date.now()-old.at<12000)return old.promise;
 const promise=(async()=>{const s=empty('live');s.sources=await Promise.all((sections[section]||[]).map(async source=>{try{const detail=await tasks[source](s);return {source,state:detail?'partial' as const:'ok' as const,detail:detail||undefined};}catch(e){return {source,state:'unavailable' as const,detail:e instanceof Error&&/^HTTP \d+$/.test(e.message)?e.message:'Connection or response unavailable'};}}));s.updated=Date.now();return s;})();
 cache.set(section,{at:Date.now(),promise});return promise;
}
