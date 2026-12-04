export type Point = {time:number; actual?:number; predicted?:number; issued?:number};
export function alignForecast(actual: [number,string][], predicted: [number,string][], source: [number,string][]): Point[] {
  const rows = new Map<number,Point>();
  for (const [t,v] of actual) if(Number.isFinite(Number(v))) rows.set(t,{time:t,actual:Number(v)});
  const timestamps = new Map(source.map(([t,v])=>[t,Number(v)]));
  for(const [t,v] of predicted){
    const issued=timestamps.get(t), cpu=Number(v);
    if(issued===undefined || !Number.isFinite(issued) || !Number.isFinite(cpu) || cpu<0 || t-issued<0 || t-issued>120) continue;
    const target=issued+300;
    rows.set(target,{...rows.get(target),time:target,predicted:cpu*1000,issued});
  }
  return [...rows.values()].sort((a,b)=>a.time-b.time);
}
export function replicas(cpu:number|null,target=100,min=2,max=8){return cpu===null||!Number.isFinite(cpu)||cpu<0||!Number.isFinite(target)||target<=0?null:Math.max(min,Math.min(max,Math.ceil(cpu/target)));}
export function change(base:number|null,next:number|null){return base===null||next===null||base===0?null:100*(next-base)/base;}
