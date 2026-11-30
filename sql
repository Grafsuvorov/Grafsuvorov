4Warning: Don’t paste code into the DevTools Console that you don’t understand or haven’t reviewed yourself. This could allow attackers to steal your identity or take control of your computer. Type "allow pasting" below and press Enter to allow pasting.

(async () => { 
    const requests = performance.getEntriesByType("resource") 
      .filter(r => r.name.includes("/api/admin/prototype-review/run-status/")); 
 
    const jobId = requests.at(-1)?.name 
      .match(/run-status\/([a-f0-9]{32})/)?.[1]; 
 
    if (!jobId) { 
      console.log("ID не найден в браузере — нужно взять его из логов API."); 
      return; 
    } 
 
    const token = localStorage.getItem("tdv_access_token") 
      || sessionStorage.getItem("tdv_access_token"); 
 
    const response = await fetch( 
      `/api/admin/prototype-review/run-status/${jobId}`,
       { headers: token ? { Authorization: `Bearer ${token}` } : {} } 
    ); 
 
    const data = await response.json(); 
    if (!response.ok) { 
      console.log(response.status, data); 
      return; 
    } 
 
    console.log({ 
      job_id: jobId, 
      status: data.status, 
      current_target: data.current_target, 
      current_file: data.current_file, 
      last_event: data.last_event, 
      error: data.error 
    }); 
  })().catch(console.error);
