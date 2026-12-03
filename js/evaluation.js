function evaluation(){
  page('TEC evaluation','Prepare and review a comparative statement');
  app.innerHTML=`
    <section class="panel"><div class="panel-head"><h2>Vendor submissions</h2><a class="link" href="/forms/new">Create a fillable form</a></div>
      <form class="panel-body toolbar" id="vendorUpload"><div class="field search">
        <label for="vendorPdfs">Completed PDFs for the same tender and item</label>
        <input type="file" accept=".pdf,application/pdf" id="vendorPdfs" multiple required></div>
        <button class="button primary">Generate preview</button></form></section>
    <p id="evalMessage" role="status" aria-live="polite"></p>
    <section class="panel" id="evalPreview" hidden></section>
    <section class="panel"><div class="panel-head"><h2>Saved TEC evaluations</h2></div>
      <div class="panel-body field"><label for="evaluationSearch">Tender name or number</label><input type="search" id="evaluationSearch"></div>
      <div class="table-wrap"><table><thead><tr><th>Tender name</th><th>Tender No.</th><th>Saved</th><th></th></tr></thead><tbody id="evalHistory"></tbody></table></div></section>`;
  const upload=document.getElementById('vendorUpload'), files=document.getElementById('vendorPdfs');
  const history=document.getElementById('evalHistory'), search=document.getElementById('evaluationSearch');
  const preview=document.getElementById('evalPreview'), message=document.getElementById('evalMessage');
  let statement, busy=false, historyRequest=0;
  async function run(task){
    if(busy)return;
    busy=true;
    message.textContent='Working…';
    const controls=[...app.querySelectorAll('button, input, select')];
    controls.forEach(control=>control.disabled=true);
    try{await task()}catch(error){message.textContent=error.message}
    finally{busy=false;controls.forEach(control=>control.disabled=false)}
  }
  async function post(action,body){
    const response=await (window.tecPost||fetch)('/api/evaluation/'+action,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    if(!response.ok)throw Error((await response.json()).error||'Request failed');
    return response;
  }
  async function refresh(){
    const request=++historyRequest;
    try{
      const items=await api('/api/evaluations?q='+encodeURIComponent(search.value));
      if(request!==historyRequest)return;
      history.innerHTML=items.map(item=>`<tr><td>${escapeHTML(item.name)}</td><td>${escapeHTML(item.tender)}</td><td>${date(item.updated)}</td><td><button class="button" data-open="${escapeHTML(item.id)}">Open</button></td></tr>`).join('')||'<tr><td colspan="4">No saved evaluations found.</td></tr>';
    }catch(error){if(request===historyRequest)message.textContent=error.message}
  }
  function render(data){
    statement=data;
    preview.hidden=false;
    const vendors=data.vendors;
    const rows=data.rows.map(row=>`<tr><td>${escapeHTML(row.sl_no)}</td><td>${escapeHTML(row.technical_spec)}</td><td>${escapeHTML(row.essential_desirable)}</td>${vendors.map(v=>{
      const response=row.vendor_responses[v.vendor_code];
      return `<td>${escapeHTML(response.compliance)}</td><td>${escapeHTML(response.remarks)}</td>`;
    }).join('')}</tr>`).join('');
    preview.innerHTML=`<div class="panel-head"><h2>Comparative statement preview</h2><strong>${escapeHTML(data.tender_no)}</strong></div>
      <div class="panel-body field"><label for="evaluationTitle">Tender name</label><input id="evaluationTitle" value="${escapeHTML(data.tender_name)}" required></div>
      <div class="table-wrap"><table><thead><tr><th>Sl. No.</th><th>Specification / document</th><th>Classification</th>${vendors.map(v=>`<th>${escapeHTML(v.vendor_name)}</th><th>Remarks</th>`).join('')}</tr></thead><tbody>${rows}</tbody></table></div>
      <div class="panel-head"><h2>TEC decisions</h2></div><div class="table-wrap"><table><thead><tr><th>Vendor</th><th>Automatic result</th><th>Reason</th><th>Final acceptance</th></tr></thead><tbody>
      ${vendors.map(v=>`<tr><td>${escapeHTML(v.vendor_name)}</td><td>${escapeHTML(v.automatic_status)}</td><td>${escapeHTML(v.summary_reason)}</td><td>${v.automatic_status==='Review Required'?`<select data-vendor="${v.vendor_code}" aria-label="Final acceptance for ${escapeHTML(v.vendor_name)}">${['Review Required','Acceptable','Not Acceptable'].map(s=>`<option ${s===v.final_status?'selected':''}>${s}</option>`).join('')}</select>`:escapeHTML(v.final_status)}</td></tr>`).join('')}</tbody></table></div>
      <div class="panel-body toolbar"><button class="button" data-action="save">Save evaluation</button><button class="button primary" data-action="excel">Download Excel</button></div>`;
  }
  upload.onsubmit=event=>{
    event.preventDefault();
    run(async()=>{
      const selected=Array.from(files.files);
      if(selected.reduce((sum,file)=>sum+file.size,0)>60_000_000)throw Error('Select PDFs totaling 60 MB or less.');
      const uploads=await Promise.all(selected.map(file=>new Promise((resolve,reject)=>{
        const reader=new FileReader();
        reader.onerror=()=>reject(Error('Unable to read '+file.name));
        reader.onload=()=>resolve({name:file.name,pdf:reader.result.split(',')[1]});
        reader.readAsDataURL(file);
      })));
      render(await (await post('analyze',{files:uploads})).json());
      message.textContent='Preview ready. Review each vendor before saving or downloading.';
    });
  };
  preview.onclick=event=>{
    const action=event.target.closest('[data-action]')?.dataset.action;
    if(!action)return;
    run(async()=>{
      const tender_name=preview.querySelector('#evaluationTitle').value.trim();
      const decisions=Object.fromEntries([...preview.querySelectorAll('[data-vendor]')].map(el=>[el.dataset.vendor,el.value]));
      const response=await post(action,{id:statement.id,revision:statement.revision,tender_name,decisions});
      if(action==='save'){
        render(await response.json());
        await refresh();
        message.textContent='Evaluation saved under '+tender_name+'.';
      }else{
        const url=URL.createObjectURL(await response.blob());
        const link=document.createElement('a');
        link.href=url;
        link.download='HAL_Comparative_Statement_'+statement.tender_no.replace(/[^a-z0-9_-]/gi,'_')+'.xlsx';
        link.click();
        setTimeout(()=>URL.revokeObjectURL(url),30000);
        message.textContent='Excel downloaded.';
      }
    });
  };
  history.onclick=event=>{
    const id=event.target.closest('[data-open]')?.dataset.open;
    if(id)run(async()=>{render(await api('/api/evaluations/'+encodeURIComponent(id)));message.textContent='Saved evaluation opened.';preview.scrollIntoView()});
  };
  search.oninput=refresh;
  refresh();
}
