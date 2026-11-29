const { chromium } = require('playwright');
(async()=>{
 const b=await chromium.launch({headless:true});
 const p=await b.newPage({viewport:{width:1280,height:720},deviceScaleFactor:2});
 await p.goto('http://127.0.0.1:8098/docs/presentacion/deck.html',{waitUntil:'networkidle'});
 await p.evaluate(()=>document.fonts.ready);
 await p.waitForTimeout(800);
 await p.screenshot({path:'docs/presentacion/portada.png'});
 const slides=await p.locator('.slide').count();
 for(let i=0;i<slides;i++) await p.locator('.slide').nth(i).screenshot({path:`docs/presentacion/slides/slide-${i+1}.png`});
 await p.pdf({path:'docs/presentacion/Mandale-deck.pdf',width:'13.333in',height:'7.5in',printBackground:true,margin:{top:'0',right:'0',bottom:'0',left:'0'},preferCSSPageSize:true});
 console.log(JSON.stringify({slides}));
 await b.close();
})();
