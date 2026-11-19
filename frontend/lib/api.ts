const BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
export function token(){ if(typeof window==='undefined') return ''; return localStorage.getItem('hdt_token') || ''; }
export async function api<T=any>(path:string, options:RequestInit={}):Promise<T>{
  const headers = new Headers(options.headers || {}); headers.set('Content-Type','application/json');
  if(token()) headers.set('Authorization',`Bearer ${token()}`);
  const response=await fetch(`${BASE}${path}`,{...options,headers,cache:'no-store'});
  const data=await response.json().catch(()=>({detail:'Unexpected server response'}));
  if(!response.ok) throw new Error(data.detail || `Request failed (${response.status})`);
  return data as T;
}
export function saveSession(data:any){ localStorage.setItem('hdt_token',data.access_token); localStorage.setItem('hdt_user',JSON.stringify(data.user)); }
export function clearSession(){ localStorage.removeItem('hdt_token'); localStorage.removeItem('hdt_user'); }

export async function downloadPatientReport(){
  const response=await fetch(`${BASE}/api/patient/report.csv`,{headers:{Authorization:`Bearer ${token()}`},cache:'no-store'});
  if(!response.ok){const body=await response.json().catch(()=>({}));throw new Error(body.detail||'Could not download report');}
  const blob=await response.blob(); const url=URL.createObjectURL(blob); const a=document.createElement('a'); a.href=url; a.download='health-twin-history.csv'; a.click(); URL.revokeObjectURL(url);
}
