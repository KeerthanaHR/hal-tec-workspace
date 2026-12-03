window.tecPost = async function(url, options) {
  const chunkSize = 3000000;
  const body = new Blob([options.body], {type:'application/json'});
  if (body.size <= chunkSize) return fetch(url,options);
  const id = crypto.randomUUID();
  const count = Math.ceil(body.size / chunkSize);
  for (let part=0; part<count; part++) {
    const start = part*chunkSize;
    const response = await fetch('/api/uploads/'+id+'/'+part,{
      method:'PUT',body:body.slice(start,start+chunkSize)
    });
    if (!response.ok) throw Error('Upload interrupted. Try again.');
  }
  return fetch(url,{method:'POST',headers:{'X-TEC-Upload':id,'X-TEC-Parts':String(count)}});
};

