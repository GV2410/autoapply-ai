const api=(path,opts={})=>fetch(path,opts).then(async r=>{const d=await r.json();if(!r.ok)throw new Error(d.detail||"Request failed");return d});
const val=id=>document.getElementById(id).value.trim();
const optionalNumber=id=>val(id)===''?null:Number(val(id));
const commaList=id=>val(id).split(',').map(item=>item.trim()).filter(Boolean);
const slugify=value=>String(value||'').toLowerCase().trim().replace(/[^a-z0-9]+/g,'-').replace(/^-+|-+$/g,'');
let indiaSearchOffset=0;
async function saveProfile(){try{await api('/api/candidate',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({full_name:val('name'),email:val('email'),location:val('location'),target_roles:val('roles'),skills:val('skills'),education:val('education'),graduation_year:val('graduation_year'),phone:val('phone'),linkedin_url:val('linkedin_url'),github_url:val('github_url'),portfolio_url:val('portfolio_url'),degree_level:val('degree_level'),discipline:val('discipline'),cgpa:optionalNumber('cgpa'),cgpa_scale:optionalNumber('cgpa_scale')})});alert('Eligibility Passport saved')}catch(e){alert(e.message)}}
async function loadProfile(){try{const p=await api('/api/candidate');if(!p)return;const fields={name:'full_name',email:'email',location:'location',roles:'target_roles',skills:'skills',education:'education',graduation_year:'graduation_year',phone:'phone',linkedin_url:'linkedin_url',github_url:'github_url',portfolio_url:'portfolio_url',degree_level:'degree_level',discipline:'discipline',cgpa:'cgpa',cgpa_scale:'cgpa_scale'};for(const [id,key] of Object.entries(fields)){const el=document.getElementById(id);if(el)el.value=p[key]??''}}catch(e){console.warn('Could not load candidate profile',e.message)}}
async function uploadResume(){const f=document.getElementById('resume').files[0];if(!f)return alert('Choose a PDF');const fd=new FormData();fd.append('file',f);try{const d=await api('/api/resume',{method:'POST',body:fd});document.getElementById('resumeMsg').textContent='Extracted '+d.characters_extracted+' characters. '+d.preview.slice(0,150)+'...'}catch(e){alert(e.message)}}
async function addJob(){try{await api('/api/jobs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({title:val('jobTitle'),company:val('company'),location:val('jobLocation')||'Not specified',url:val('jobUrl'),description:val('description'),source:'User submitted',eligible_degree_levels:commaList('eligibleDegrees'),eligible_disciplines:commaList('eligibleDisciplines'),graduation_years:commaList('eligibleYears'),min_cgpa:optionalNumber('minimumCgpa'),cgpa_scale:optionalNumber('jobCgpaScale')})});['jobTitle','company','jobLocation','jobUrl','description','eligibleDegrees','eligibleDisciplines','eligibleYears','minimumCgpa','jobCgpaScale'].forEach(id=>document.getElementById(id).value='');loadJobs()}catch(e){alert(e.message)}}
async function importCSV(){const f=document.getElementById('csvFile').files[0];if(!f)return alert('Choose a CSV');const fd=new FormData();fd.append('file',f);try{const d=await api('/api/jobs/import-csv',{method:'POST',body:fd});document.getElementById('csvMsg').textContent='Imported '+d.added+' jobs; skipped '+d.skipped+' duplicates/invalid rows.';loadJobs()}catch(e){alert(e.message)}}
async function discoverFreehire(){try{document.getElementById('freehireMsg').textContent='Searching Freehire...';const d=await api('/api/jobs/discover/freehire',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({query:val('freehireQuery'),country_code:val('freehireCountry')||'IN',category:val('freehireCategory'),seniority:val('freehireSeniority'),limit:20})});document.getElementById('freehireMsg').textContent='Found '+d.found+' listings; saved '+d.added+' new jobs and skipped '+d.skipped+' duplicates.';if(d.meta?.ignored_params?.length)document.getElementById('freehireMsg').textContent+=' Ignored filters: '+d.meta.ignored_params.join(', ');loadJobs()}catch(e){document.getElementById('freehireMsg').textContent=e.message}}
async function discoverJobSources(){
  const root=document.getElementById('discoverMsg');
  const sites=val('discoverSites').split(',').map(x=>x.trim().toLowerCase()).filter(Boolean);
  if(!sites.length){
    root.textContent='Enter one or more JobSpy sources already enabled in backend/.env, or use the India-first search panel above.';
    return;
  }
  try{
    const status=await api('/api/jobs/sources');
    if(!status.jobspy?.installed){
      root.textContent='JobSpy is not installed. This advanced tool is optional; use the India-first search panel above. To enable JobSpy, install backend/requirements-jobspy.txt first.';
      return;
    }
    const allowed=status.jobspy?.allowed_sites||[];
    const missing=sites.filter(site=>!allowed.includes(site));
    if(missing.length){
      root.textContent='These sources are not enabled in JOBSPY_ALLOWED_SITES: '+missing.join(', ')+'. Add only sources whose terms permit automated access, restart the backend, or use India-first search above.';
      return;
    }
    const restricted=sites.filter(site=>['linkedin','naukri','indeed'].includes(site));
    const authorized=status.jobspy?.authorized_sites||[];
    const unauthorised=restricted.filter(site=>!authorized.includes(site));
    if(unauthorised.length){
      root.textContent='Automated access to '+unauthorised.join(', ')+' requires written platform permission. Use the direct board-search links above instead.';
      return;
    }
    root.textContent='Searching the selected JobSpy sources...';
    const d=await api('/api/jobs/discover',{
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({
        query:val('discoverQuery'),
        location:val('discoverLocation')||'India',
        sites,
        results_wanted:10,
        hours_old:Number(val('discoverHours')||72)
      })
    });
    root.textContent='JobSpy found '+d.found+' listings; saved '+d.added+' new jobs and skipped '+d.skipped+' duplicates.';
    loadJobs();
  }catch(e){root.textContent=e.message}
}

function buildPlatformSearchLinks(){
  const query=val('platformQuery');
  const location=val('platformLocation')||'India';
  const root=document.getElementById('platformSearchLinks');
  if(!query){root.textContent='Enter a job title or keywords first.';return}
  const city=location.split(',')[0].trim()||'India';
  const linkedin='https://www.linkedin.com/jobs/search/?'+new URLSearchParams({keywords:query,location});
  const indeed='https://in.indeed.com/jobs?'+new URLSearchParams({q:query,l:location});
  const naukri='https://www.naukri.com/'+(slugify(query)||'jobs')+'-jobs-in-'+(slugify(city)||'india');
  const scoped=(domain)=>'https://www.google.com/search?'+new URLSearchParams({q:'site:'+domain+' '+query+' '+location});
  const links=[
    ['LinkedIn Jobs',linkedin],
    ['Naukri Jobs',naukri],
    ['Indeed India',indeed],
    ['Foundit search',scoped('foundit.in')],
    ['Internshala search',scoped('internshala.com')],
    ['Instahyre search',scoped('instahyre.com')],
    ['Cutshort search',scoped('cutshort.io')],
    ['Wellfound search',scoped('wellfound.com')],
    ['Freshersworld search',scoped('freshersworld.com')],
    ['Apna search',scoped('apna.co')]
  ];
  root.innerHTML=links.map(([name,url])=>
    '<a class="platform-link" target="_blank" rel="noopener noreferrer" href="'+esc(url)+'">'+esc(name)+' ↗</a>'
  ).join('');
}

async function searchIndiaJobs(offset=0){
  const root=document.getElementById('indiaSearchMsg');
  const limit=50;
  const safeOffset=Math.max(0,Number(offset)||0);
  const payload={
    query:val('indiaSearchQuery'),
    country_code:'IN',
    city:val('indiaSearchCity'),
    category:val('indiaSearchCategory'),
    seniority:'intern,junior',
    employment_type:val('indiaSearchEmployment'),
    work_mode:val('indiaSearchWorkMode'),
    posted_within_days:Number(val('indiaSearchPosted')||30),
    open_within_days:Number(val('indiaSearchPosted')||30),
    experience_years_max:Number(val('indiaSearchExperience')||1),
    include_unspecified_seniority:true,
    include_unspecified_experience:true,
    source_type:'',
    limit,
    offset:safeOffset
  };
  if(payload.query.length<2){root.textContent='Enter at least two characters for the job role or skill.';return}
  root.textContent='Searching India job listings...';
  try{
    const d=await api('/api/jobs/discover/freehire',{
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify(payload)
    });
    indiaSearchOffset=safeOffset;
    const total=Number.isInteger(d.meta?.total)?d.meta.total:null;
    const totalText=total===null?'':' Total matching the filters: '+total+'.';
    const ignored=d.meta?.ignored_params?.length
      ?' Some filters were not recognised by the provider: '+d.meta.ignored_params.map(item=>item.param||item).join(', ')+'.'
      :'';
    root.textContent='India search complete: '+d.found+' returned, '+d.added+' new jobs saved, '+d.skipped+
      ' duplicates skipped.'+totalText+ignored;
    const prev=document.getElementById('indiaPrev');
    const nextButton=document.getElementById('indiaNext');
    if(prev)prev.disabled=safeOffset===0;
    if(nextButton)nextButton.disabled=d.page?.has_more===false || d.found===0;
    loadJobs();
  }catch(e){root.textContent=e.message}
}

async function searchGoogleJobs(){
  const root=document.getElementById('googleJobsMsg');
  const query=val('googleJobsQuery');
  if(query.length<2){root.textContent='Enter a role or skill to search.';return}
  root.textContent='Searching India Google Jobs results...';
  try{
    const d=await api('/api/jobs/discover/google',{
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({query,location:val('googleJobsLocation')||'India',limit:20})
    });
    root.textContent='Google Jobs returned '+d.found+' listings; saved '+d.added+' new jobs and skipped '+d.skipped+
      ' duplicates. Open each source link to verify details and apply.';
    loadJobs();
  }catch(e){root.textContent=e.message}
}

async function discoverCompanyBoard(){
  const root=document.getElementById('companyBoardMsg');
  const career_url=val('companyBoardUrl');
  if(!career_url){root.textContent='Paste one actual company careers-board URL first.';return}
  if((career_url.match(/https?:\/\//gi)||[]).length!==1||/\s/.test(career_url)){
    root.textContent='Enter exactly ONE URL. Do not paste all three example URL formats into this field.';
    return;
  }
  let parsed;
  try{parsed=new URL(career_url)}catch(e){
    root.textContent='That URL is not valid. Copy the company-board URL from the employer careers page.';
    return;
  }
  const supportedHosts=['boards.greenhouse.io','job-boards.greenhouse.io','jobs.lever.co','jobs.eu.lever.co','jobs.ashbyhq.com'];
  if(parsed.protocol!=='https:'||!supportedHosts.includes(parsed.hostname.toLowerCase())){
    root.textContent='Supported hosts: Greenhouse, Lever and Ashby. Paste the public board URL, not the company homepage.';
    return;
  }
  const slug=parsed.pathname.split('/').filter(Boolean)[0]?.toLowerCase();
  if(['company','your-company','company-name','board-token','token'].includes(slug)){
    root.textContent='“company” is only a placeholder. Replace it with a real employer board name. Try the demo URL shown above: https://jobs.ashbyhq.com/ramp';
    return;
  }
  root.textContent='Checking the public company board...';
  try{
    const d=await api('/api/jobs/discover/company-board',{
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({career_url,query:val('companyBoardQuery'),limit:50})
    });
    root.textContent='Found '+d.found+' matching '+d.provider+' postings for '+d.board+
      '; imported '+d.added+' new jobs and skipped '+d.skipped+' duplicates.';
    loadJobs();
  }catch(e){root.textContent=e.message}
}

async function loadSourceStatus(){
  const root=document.getElementById('sourceStatus');
  if(!root)return;
  try{
    const s=await api('/api/jobs/sources');
    const freehire=s.freehire.enabled
      ?'Freehire enabled ('+s.freehire.mode.replaceAll('_',' ')+')'
      :'Freehire disabled — local personal use can be enabled in backend/.env';
    const jobspy=s.jobspy.installed
      ?'JobSpy installed; configured: '+(s.jobspy.allowed_sites.join(', ')||'none')
      :'JobSpy not installed (optional)';
    const google=s.google_jobs?.enabled?'Google Jobs / SerpApi enabled':'Google Jobs optional — add SERPAPI_API_KEY to backend/.env';
    root.textContent='Source status: '+freehire+'. '+google+'. '+jobspy+'. Greenhouse, Lever and Ashby public-board import is ready.';
  }catch(e){root.textContent='Could not read source status: '+e.message}
}

async function loadJobs(){
  try{
    const p=new URLSearchParams({q:val('q'),location:val('locFilter')});
    const jobs=await api('/api/jobs?'+p);
    document.getElementById('jobs').innerHTML=jobs.map(j=>{
      const meta=[j.location,j.source,j.posted_at,j.work_mode,j.employment_type].filter(Boolean).join(' · ');
      const skillList=Array.isArray(j.skills)?j.skills.slice(0,12).join(', '):'';
      const jobUrl=safeHttpUrl(j.url);
      const sourceUrl=safeHttpUrl(j.source_url);
      const isFreehire=String(j.source||'').startsWith('Freehire');
      const primaryLinkLabel=isFreehire?'Open via Freehire ↗':'Open application link ↗';
      const originalLink=sourceUrl&&sourceUrl!==jobUrl
        ?' <a target="_blank" rel="noopener noreferrer" href="'+esc(sourceUrl)+'">Source page ↗</a>'
        :'';
      return '<div class="job"><h3>'+esc(j.title)+' · '+esc(j.company)+'</h3>'+
        '<div class="job-meta">'+esc(meta)+'</div>'+
        (skillList?'<p class="job-skills"><strong>Skills:</strong> '+esc(skillList)+'</p>':'')+
        '<p>'+esc((j.description||'').slice(0,280))+'</p>'+
        '<div class="job-actions">'+
        '<button onclick="checkEligibility('+j.id+')">Check eligibility</button>'+
        '<button class="secondary" onclick="match('+j.id+')">Match resume</button>'+
        '<button class="secondary" onclick="draft('+j.id+')">Cover letter</button>'+
        '<button class="secondary" onclick="track('+j.id+')">Track</button>'+
        (jobUrl?' <a target="_blank" rel="noopener noreferrer" href="'+esc(jobUrl)+'">'+primaryLinkLabel+'</a>':'')+
        originalLink+
        '</div><div id="eligibility-'+j.id+'"></div><div id="result-'+j.id+'"></div></div>';
    }).join('')||'<p class="muted">No jobs yet. Run an India search, add a listing or import a CSV.</p>';
  }catch(e){alert(e.message)}
}

async function checkEligibility(id){
  const root=document.getElementById('eligibility-'+id);
  if(!root)return;
  root.innerHTML='<div class="match-card">Checking saved candidate facts against the job criteria...</div>';
  try{
    const d=await api('/api/jobs/'+id+'/eligibility');
    const rows=(d.checks||[]).map(item=>{
      const state=item.result==='match'?'MATCH':item.result==='mismatch'?'MISMATCH':'UNCONFIRMED';
      return '<div class="eligibility-check"><strong>'+esc(item.key.replaceAll('_',' '))+' · '+state+'</strong>'+
        '<p>'+esc(item.explanation)+'</p>'+
        '<div class="eligibility-meta"><span class="tag">Requirement: '+esc(item.requirement)+'</span>'+
        (item.candidate_value!==null?'<span class="tag">Your record: '+esc(String(item.candidate_value))+'</span>':'')+
        '</div></div>';
    }).join('');
    root.innerHTML='<div class="match-card"><p><strong>'+esc(d.label)+'</strong></p><p>'+esc(d.summary)+'</p>'+
      (rows||'<p>No structured eligibility criteria were entered for this job.</p>')+
      '<p class="muted">'+esc(d.disclaimer)+'</p></div>';
  }catch(e){root.textContent='Could not assess eligibility: '+e.message}
}
async function match(id){try{const d=await api('/api/jobs/'+id+'/match');const rows=Object.entries(d.breakdown||{}).map(([name,item])=>`<div><strong>${esc(name)}:</strong> ${item.score===null?'Not enough data':item.score+'%'} <span class="tag">(weight ${item.weight}%)</span></div>`).join('');document.getElementById('result-'+id).innerHTML=`<div class="match-card"><p><span class="score">${d.score}% compatibility</span> · ${d.dimensions_scored} dimensions scored</p>${rows}<p>Matched skills: ${esc((d.matched_skills||[]).join(', ')||'None detected')}<br>Missing skills: ${esc((d.missing_skills||[]).join(', ')||'None detected')}</p><span class="tag">${esc(d.notice)}</span></div>`}catch(e){alert(e.message)}}
async function draft(id){try{const d=await api('/api/jobs/'+id+'/cover-letter',{method:'POST'});const w=window.open('','_blank');w.document.write('<pre style="white-space:pre-wrap;font:15px Arial;padding:25px">'+esc(d.draft)+'</pre>')}catch(e){alert(e.message)}}
async function track(id){try{await api('/api/applications',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({job_id:id,status:'Saved'})});loadApplications()}catch(e){alert(e.message)}}
async function loadApplications(){try{const items=await api('/api/applications');document.getElementById('apps').innerHTML=items.map(a=>`<div class="job"><strong>${esc(a.job_title)} · ${esc(a.company)}</strong><p>Status: ${esc(a.status)}</p></div>`).join('')||'<p class="muted">No tracked applications yet.</p>'}catch(e){alert(e.message)}}
function esc(s){return String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}\nfunction safeHttpUrl(value){
  const raw=String(value??'').trim();
  try{
    const parsed=new URL(raw);
    return parsed.protocol==='http:'||parsed.protocol==='https:'?parsed.href:'';
  }catch(e){return ''}
}
loadProfile();loadJobs();loadApplications();


async function loadDemoSubmissions(){
  const root=document.getElementById('demoSubmissions');
  if(!root)return;
  try{
    const items=await api('/api/demo-submissions');
    root.innerHTML=items.map(item=>{
      const created=new Date(item.created_at).toLocaleString();
      return '<div class="job"><strong>'+esc(item.confirmation_id)+'</strong>'+
        '<p>'+esc(item.full_name)+' · '+esc(item.email)+'</p>'+
        '<span class="tag">'+esc(created)+'</span></div>';
    }).join('')||'<p class="muted">No local demo submissions yet. Submit the mock form to create a test record.</p>';
  }catch(e){
    root.textContent='Could not load demo history: '+e.message;
  }
}
loadDemoSubmissions();
loadSourceStatus();
