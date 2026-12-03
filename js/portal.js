'use strict';
const app=document.getElementById('app'),title=document.getElementById('pageTitle'),subtitle=document.getElementById('pageSubtitle');
const escapeHTML=value=>String(value??'').replace(/[&<>'"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[c]));
const date=value=>value?new Date(value).toLocaleString(undefined,{dateStyle:'medium',timeStyle:'short'}):'—';
const badge=value=>`<span class="status ${escapeHTML(value).replaceAll(' ','-')}">${escapeHTML(value)}</span>`;
async function api(path){const response=await fetch(path,{cache:'no-store'});const result=await response.json();if(!response.ok)throw Error(result.error||'Request failed');return result}
function page(name,description){title.textContent=name;subtitle.textContent=description;document.querySelectorAll('[data-route]').forEach(a=>a.classList.toggle('active',location.pathname.startsWith('/'+a.dataset.route)))}
function loading(){app.innerHTML='<div class="panel"><div class="empty">Loading records…</div></div>'}
function failure(error){app.innerHTML=`<div class="notice"><strong>Unable to load this page.</strong> ${escapeHTML(error.message)}</div>`}
function empty(titleText,body){return `<div class="empty"><strong>${escapeHTML(titleText)}</strong>${escapeHTML(body)}</div>`}
const actorName=value=>escapeHTML(value==='Local Administrator'?'Local user':value);
const formTableHeaders='<th>Tender No.</th><th>Form number</th><th>Product</th><th>Part number</th><th>Status</th><th>Updated</th><th></th>';
function formRows(items){
  if(!items.length)return `<tr><td colspan="7">${empty('No forms found','Create a form or change the search filters.')}</td></tr>`;
  return items.map(f=>{
    const url='/forms/'+encodeURIComponent(f.id);
    return `<tr><td><a class="form-number" href="${url}">${escapeHTML(f.tender||'No tender number')}</a></td><td>${escapeHTML(f.form_number)}<div class="muted">Version ${f.latest_version}</div></td><td><strong>${escapeHTML(f.title)}</strong></td><td>${escapeHTML(f.part||'—')}</td><td>${badge(f.status)}</td><td>${date(f.updated_at)}</td><td><a class="link" href="${url}">View</a></td></tr>`;
  }).join('');
}
async function dashboard(){page('Dashboard','Technical specification document control');loading();try{const s=await api('/api/stats');app.innerHTML=`<section class="hero"><div><h2>Technical Specification Form Generator</h2><p>Create controlled forms, preserve revisions and issue traceable fillable PDFs.</p></div><a class="button light" href="/forms/new">Create new form</a><a class="button light" href="/evaluation">Prepare comparative statement</a></section><section class="cards"><article class="stat-card"><span class="label">Total forms</span><strong>${s.totalForms}</strong><small>All controlled records</small></article><article class="stat-card"><span class="label">Drafts</span><strong>${s.statuses.Draft||0}</strong><small>Work in progress</small></article><article class="stat-card"><span class="label">Approved / issued</span><strong>${(s.statuses.Approved||0)+(s.statuses.Issued||0)}</strong><small>Controlled documents</small></article><article class="stat-card"><span class="label">Shared templates</span><strong>${s.templates}</strong><small>Reusable specifications</small></article></section><section class="panel"><div class="panel-head"><h2>Recently updated forms</h2><a class="link" href="/forms">View complete history</a></div><div class="table-wrap"><table><thead><tr>${formTableHeaders}</tr></thead><tbody>${formRows(s.recent)}</tbody></table></div></section>`}catch(e){failure(e)}}
function forms(){
  page('Form history','Find saved drafts and issued PDFs by tender number');
  app.innerHTML=`
    <section class="panel">
      <div class="panel-head"><h2>Controlled forms</h2><a class="button primary" href="/forms/new">Create new form</a></div>
      <div class="panel-body">
        <form class="toolbar" id="searchForms" role="search" aria-label="Search Form History">
          <div class="field search"><label for="formSearch">Tender No.</label><input type="search" id="formSearch" placeholder="Enter tender number"></div>
          <div class="field"><label for="statusFilter">Status</label><select id="statusFilter"><option value="">All statuses</option>${['Draft','Under Review','Changes Requested','Approved','Issued','Archived'].map(x=>`<option>${x}</option>`).join('')}</select></div>
          <button class="button" id="searchButton" type="submit">Search</button>
        </form>
      </div>
      <div class="table-wrap"><table><thead><tr>${formTableHeaders}</tr></thead><tbody id="formsBody"><tr><td colspan="7">${empty('Loading','Retrieving form history.')}</td></tr></tbody></table></div>
    </section>`;
  const form=document.getElementById('searchForms');
  const search=document.getElementById('formSearch');
  const status=document.getElementById('statusFilter');
  const rows=document.getElementById('formsBody');
  let timer, requestId=0;
  async function load(){
    clearTimeout(timer);
    const id=++requestId;
    const query=new URLSearchParams({q:search.value,status:status.value});
    try{
      const matches=await api('/api/forms?'+query);
      if(id===requestId)rows.innerHTML=formRows(matches);
    }catch(error){
      if(id===requestId)rows.innerHTML=`<tr><td colspan="7">${empty('Unable to search Form History',error.message)}</td></tr>`;
    }
  }
  form.onsubmit=event=>{event.preventDefault();load()};
  search.oninput=()=>{
    ++requestId;
    clearTimeout(timer);
    timer=setTimeout(load,200);
  };
  status.onchange=load;
  load();
}
async function formDetail(id){page('Form record','Version history and controlled documents');loading();try{const r=await api('/api/forms/'+encodeURIComponent(id)),f=r.form,statuses=['Draft','Under Review','Changes Requested','Approved','Issued','Archived'];app.innerHTML=`<div class="panel-head" style="padding:0 0 18px;border:0"><div><div class="form-number">${escapeHTML(f.form_number)}</div><h2 style="margin:3px 0">${escapeHTML(f.title)}</h2>${badge(f.status)}</div><div><a class="button" href="/forms">Back to history</a> <a class="button primary" href="/forms/new?form=${encodeURIComponent(f.id)}">Open latest version</a></div></div><div class="split"><div><section class="panel"><div class="panel-head"><h2>Form details</h2></div><div class="panel-body"><div class="detail-list"><div class="detail-item"><small>Tender No.</small><strong>${escapeHTML(f.tender||'—')}</strong></div><div class="detail-item"><small>Part number</small><strong>${escapeHTML(f.part||'—')}</strong></div><div class="detail-item"><small>Created by</small><strong>${actorName(f.created_by)}</strong></div><div class="detail-item"><small>Last updated</small><strong>${date(f.updated_at)}</strong></div></div></div></section><section class="panel"><div class="panel-head"><h2>Workflow</h2></div><div class="panel-body"><div class="toolbar"><div class="field" style="flex:1"><label for="workflowStatus">New status</label><select id="workflowStatus">${statuses.map(x=>`<option ${x===f.status?'selected':''}>${x}</option>`).join('')}</select></div><button class="button primary" id="saveStatus">Save status as new version</button></div><p class="muted" id="workflowMessage" style="margin-bottom:0">Every status change is retained in version history and the audit trail.</p></div></section></div><section class="panel"><div class="panel-head"><h2>Version history</h2></div><div class="panel-body"><div class="timeline">${r.versions.map(v=>`<div class="timeline-item"><strong>Version ${v.version} · ${escapeHTML(v.status)}</strong><small>${date(v.created_at)} by ${actorName(v.created_by)}</small><div class="muted">${escapeHTML(v.change_note||'No change note')}</div>${v.pdf_path?`<a class="link" target="_blank" href="/api/forms/${encodeURIComponent(f.id)}/versions/${v.version}/pdf">Open stored PDF</a>`:''}</div>`).join('')}</div></div></section></div>`;document.getElementById('saveStatus').onclick=async()=>{const state=document.getElementById('workflowStatus').value,note=prompt('Reason for status change',`Changed from ${f.status} to ${state}`);if(note===null)return;const button=document.getElementById('saveStatus');button.disabled=true;try{const response=await fetch('/api/forms',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({formId:f.id,status:state,changeNote:note,data:r.data})}),result=await response.json();if(!response.ok)throw Error(result.error||'Status could not be saved');await formDetail(id)}catch(error){document.getElementById('workflowMessage').textContent=error.message;button.disabled=false}}}catch(e){failure(e)}}
async function templates(){page('Templates','Shared reusable technical specification layouts');loading();try{const items=await api('/api/templates');app.innerHTML=`<div class="notice">Templates are stored in the central LAN database. Edit or create templates from the form generator.</div><section class="panel"><div class="panel-head"><h2>Shared templates</h2><a class="button primary" href="/forms/new">Open form generator</a></div><div class="table-wrap"><table><thead><tr><th>Template</th><th>Detail fields</th><th>Specifications</th><th>Last updated</th></tr></thead><tbody>${items.length?items.map(x=>`<tr><td><strong>${escapeHTML(x.name)}</strong></td><td>${x.data.detailFields?.length||0}</td><td>${x.data.rows?.length||0}</td><td>${date(x.updatedAt)}</td></tr>`).join(''):`<tr><td colspan="4">${empty('No shared templates','Save a template from the form generator.')}</td></tr>`}</tbody></table></div></section>`}catch(e){failure(e)}}
async function audit(){page('Audit trail','Chronological history of controlled system actions');loading();try{const items=await api('/api/audit');app.innerHTML=`<section class="panel"><div class="panel-head"><h2>Recent activity</h2><span class="muted">Latest 500 events</span></div><div class="table-wrap"><table><thead><tr><th>Date and time</th><th>Action</th><th>Record</th><th>User</th><th>Details</th></tr></thead><tbody>${items.length?items.map(x=>`<tr><td>${date(x.created_at)}</td><td><strong>${escapeHTML(x.event_type)}</strong></td><td>${escapeHTML(x.entity_type)}<div class="muted">${escapeHTML(x.entity_id)}</div></td><td>${actorName(x.actor)}</td><td>${escapeHTML(x.detail)}</td></tr>`).join(''):`<tr><td colspan="5">${empty('No audit events','Actions will appear here after forms or templates are saved.')}</td></tr>`}</tbody></table></div></section>`}catch(e){failure(e)}}
async function route(){const path=location.pathname;closeMenu();if(path==='/'||path==='/dashboard')return dashboard();if(path==='/evaluation')return evaluation();if(path==='/forms')return forms();if(path.startsWith('/forms/')&&path!=='/forms/new')return formDetail(decodeURIComponent(path.slice(7)));if(path==='/templates')return templates();if(path==='/audit')return audit();return dashboard()}
document.addEventListener('click',e=>{const link=e.target.closest('a');if(!link||link.target||link.origin!==location.origin||link.pathname==='/forms/new')return;e.preventDefault();history.pushState({},'',link.href);route()});window.addEventListener('popstate',route);
const sidebar=document.getElementById('sidebar'),backdrop=document.getElementById('backdrop');function closeMenu(){sidebar.classList.remove('open');backdrop.classList.remove('open')}document.getElementById('menuButton').onclick=()=>{sidebar.classList.toggle('open');backdrop.classList.toggle('open')};backdrop.onclick=closeMenu;
route();
