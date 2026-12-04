import type {Point} from './math';
export type Status = {source:string; state:'ok'|'unavailable'|'demo'|'partial'; detail?:string};
export type Metric = {label:string; value:number|null; unit:string; detail?:string};
export type Build = {job:string; number:number; result:string; duration:number; timestamp:number; url:string};
export type Model = {name:string; alias:string; version:string; status:string; runId?:string; metrics:Record<string,number>; params:Record<string,string>; tags:Record<string,string>};
export type Benchmark = {mode:string; requests:number; failures:number; error_rate_percent:number; average_latency_ms:number; p95_ms:number; p99_ms:number; requests_per_second:number; initial_replicas:number; max_ready_replicas:number; average_ready_replicas:number; ready_pod_minutes:number; observed_duration_seconds:number; external_metric_samples:number};
export type ReplicaPoint = {time:number; ready:number; desired:number};
export type NodeRow = {name:string; ready:string; cpu:string; memory:string; address:string};
export type PodRow = {name:string; namespace:string; node:string; phase:string; restarts:number};
export type EventRow = {time:string; reason:string; message:string};
export type Snapshot = {mode:'live'|'demo'; updated:number; sources:Status[]; metrics:Metric[]; cpu:Point[]; replicas:ReplicaPoint[]; nodes:NodeRow[]; pods:PodRow[]; events:EventRow[]; hpa:{mode:string; current:number|null; desired:number|null; min:number; max:number; target:number|null; conditions:{type:string;status:string;reason:string}[]}|null; models:Model[]; serving:{name:string;version:string;alias:string;unit:string;features:string[];horizon:number}|null; builds:Build[]; benchmarks:Benchmark[]; benchmarkBuild:number|null; benchmarkResult:string|null; benchmarkReplicas:Record<string,ReplicaPoint[]>; alerts:{name:string;severity:string;state:string}[]};
export function empty(mode:'live'|'demo'):Snapshot{return {mode,updated:Date.now(),sources:[],metrics:[],cpu:[],replicas:[],nodes:[],pods:[],events:[],hpa:null,models:[],serving:null,builds:[],benchmarks:[],benchmarkBuild:null,benchmarkResult:null,benchmarkReplicas:{},alerts:[]};}
