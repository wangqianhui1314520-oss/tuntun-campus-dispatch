window.infoRequest=fetch('/api/info').then(r=>r.json()).then(g=>{document.getElementById('company').textContent=g.brand;document.title=document.title.split(' · ')[0]+' · '+g.brand;return g});

