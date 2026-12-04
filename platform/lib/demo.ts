import {empty,type Snapshot} from './types';
export function demo():Snapshot{
 const s=empty('demo'), now=Math.floor(Date.now()/60000)*60;
 s.sources=['Prometheus','Kubernetes','MLflow','Jenkins','Prediction API','Benchmark artifacts'].map(source=>({source,state:'demo',detail:'Synthetic preview'}));
 s.metrics=[{label:'Actual CPU',value:320,unit:'mCPU'},{label:'Predicted CPU',value:575,unit:'mCPU'},{label:'Ready replicas',value:4,unit:'Pods'},{label:'Request rate',value:5.2,unit:'req/s'},{label:'Memory',value:184,unit:'MiB'},{label:'CPU throttling',value:3.2,unit:'%'},{label:'Forecast age',value:42,unit:'s'},{label:'Forecast valid',value:1,unit:''},{label:'P95 latency',value:242,unit:'ms'}];
 s.cpu=Array.from({length:36},(_,i)=>({time:now+(i-30)*60,actual:i<=30?Math.round(240+130*Math.sin(i/5)+i*5):undefined,predicted:i>=5?Math.round(260+125*Math.sin((i-1)/5)+i*5):undefined}));
 s.replicas=Array.from({length:31},(_,i)=>({time:now+(i-30)*60,ready:i<10?2:i<19?3:4,desired:i<8?2:i<17?3:4}));
 s.nodes=['k8s-master','k8s-worker-01','k8s-worker-02'].map((name,i)=>({name,ready:'Ready',cpu:i?'2 cores':'2 cores',memory:i?'3 GiB':'2 GiB',address:`192.168.56.${20+i}`}));
 s.pods=[...Array.from({length:4},(_,i)=>({name:`kubescale-workload-demo-${i+1}`,namespace:'workloads',node:`k8s-worker-0${i%2+1}`,phase:'Running',restarts:0})),{name:'kubescale-prediction-demo',namespace:'ml-serving',node:'k8s-worker-02',phase:'Running',restarts:0}];
 s.hpa={mode:'hybrid',current:4,desired:6,min:2,max:8,target:100,conditions:[{type:'AbleToScale',status:'True',reason:'Demo'},{type:'ScalingActive',status:'True',reason:'Demo'}]};
 s.events=[{time:new Date(Date.now()-60000).toISOString(),reason:'SuccessfulRescale',message:'Demo: new size 6; external metric above target'}];
 s.models=[{name:'kubescale-alibaba-cpu-forecaster',alias:'champion',version:'1',status:'READY',metrics:{},params:{},tags:{}},{name:'kubescale-kubernetes-cpu-forecaster',alias:'shadow',version:'1',status:'READY',metrics:{test_mae:189.4036,test_rmse:229.3739,persistence_mae:342.6148,mae_improvement_percent:44.7182},params:{training_rows:'25',test_rows:'15',n_estimators:'100',horizon_minutes:'5'},tags:{production_ready:'false'}}];
 s.serving={name:s.models[1].name,version:'1',alias:'shadow',unit:'millicores',features:['cpu_millicores','memory_mib','requests_per_second','replicas','cpu_throttling_percent',...['cpu_millicores','requests_per_second'].flatMap(n=>[...([1,5,10].map(l=>`${n}_lag_${l}`)),...([3,5].map(w=>`${n}_rolling_mean_${w}`))])],horizon:5};
 s.builds=['KubeScale-AI-Pipeline','KubeScale-AI-CT','KubeScale-AI-Benchmark'].flatMap((job,i)=>[1,2,3].map(n=>({job,number:4-n,result:i===2&&n===1?'RUNNING':'SUCCESS',duration:180000+i*60000,timestamp:Date.now()-n*3600000,url:''})));
 // No fabricated benchmark results, even in demo mode.
 return s;
}
