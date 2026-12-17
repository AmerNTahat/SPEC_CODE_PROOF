// Firefox receives a cue and a validated local dashboard. External editor links stay inert.
const [cue, number, total] = arguments;
const one = (s, root = document) => root.querySelector(s);
const named = (s, label) => Array.from(document.querySelectorAll(s))
    .find(e => e.textContent.trim() === label);
const make = (type, text, css, parent = document.body) => {
    const e = document.createElement(type);
    e.textContent = text;
    e.style.cssText = css;
    parent.append(e);
    return e;
};
const row = () => named('button.disclose', cue.focus);
const view = cue.view;
let focus, scroll, preview, footerRoot = document.body;
const chapter = cue.chapter;
document.body.style.paddingBottom = '100vh';
if (view === 'capture') {
    const pane = make('div','','position:fixed;inset:0;background:white;z-index:50');
    const band = make('div','','display:flex;align-items:center;background:#102e47;color:white;height:65px',pane);
    make('strong',cue.left,'padding-left:38px;width:50%;font:bold 23px system-ui',band);
    make('strong',cue.right,'padding-left:34px;font:bold 23px system-ui;color:#92ebda',band);
    const wrap = make('div','','position:relative;height:689px;overflow:hidden',pane);
    const width = 1600 / cue.panes.length;
    cue.panes.forEach(({image,x=0,y=0}, index) => {
        const box = make('div','',`position:absolute;top:0;height:689px;overflow:hidden;width:${width}px;left:${index*width}px`,wrap);
        make('div','',`position:absolute;top:${y}px;left:${x}px;width:1600px;height:826px;background-size:1600px auto;background-image:url(data:image/png;base64,${image})`,box);
    });
    for (const [x,y,w,h] of cue.marks || []) {
        make('div','',`position:absolute;border-radius:4px;outline:4px solid #173b64;box-shadow:0 0 0 6px white;left:${x}px;top:${y}px;width:${w}px;height:${h}px`,wrap);
    }
    focus = band;
} else if (view === 'editor') {
    row().click();
    const pair = row().closest('tbody').querySelectorAll('.artifact button.preview');
    if (pair[0].dataset.line !== '88' || pair[1].dataset.line !== '82') throw Error('Review the editor capture for these source revisions');
    const pane=make('div','','position:fixed;inset:0;background:#f1f5f8;z-index:50');
    const band=make('div','','display:flex;align-items:center;background:#102e47;color:white;height:67px',pane);
    make('strong','K    /    Baseline     ·     line 88','padding-left:50px;width:50%;font: bold 24px system-ui',band);
    make('strong','K+    /    Retained knowledge     ·     line 82','padding-left:50px;font:bold 24px system-ui;color:#92ebda',band);
    const viewport=make('div','','height:684px;overflow:hidden;position:relative',pane);
    const frame=make('div','','position:absolute;top:0;left:0;width:1860px;height:860px;transform-origin:top left;transform:scale(0.86)',viewport);
    frame.style.backgroundImage='url(data:image/png;base64,'+cue.image+')';
    const marks={
        both:[[24,364,855,28],[937,364,865,28]],
        left:[[24,394,855,105]],'left-out':[[24,502,855,105]],
        right:[[937,394,865,79]], bound:[[24,470,855,29],[937,470,865,29]],
        'right-out':[[937,501,865,105]]
    };
    for(const [x,y,w,h] of marks[cue.stage]) {
        make('div','', 'position:absolute;border-radius:5px;outline:4px solid #163963;box-shadow:0 0 0 6px white;left:'+x+'px;top:'+y+'px;width:'+w+'px;height:'+h+'px',frame);
    }
    focus=band;
} else if(view === 'budget') {
    const pane=make('div','','position:fixed;inset:0;background:#f4f8fa;z-index:50;padding:55px 5%');
    make('strong','SNG    /    MODEL CHECKPOINT       •       ONE TASK PER RUN','font: bold 20px system-ui;letter-spacing:2px;color:#07695e',pane);
    make('h1','What did the budget buy?','font-size:48px;color:#142f48;margin:18px 0',pane);
    make('p','Each run had 500,000 measured tokens, 24 minutes and up to six repairs.','font-size:26px',pane);
    const grid=make('div','','margin:35px 0 28px;background:white;border-radius:12px;overflow:hidden',pane);
    const labels=['Run','Completed','Tokens used','Est. spend','Cost per completion'];
    for(const [i,row] of [labels,...cue.costs].entries()) {
        const line=make('div','','display:grid;grid-template-columns:0.55fr 1fr 1fr 1fr 1.48fr;align-items:center;height:90px;padding:0 30px;border-bottom:1px solid #c2d6df;font: bold '+(i?31:23)+'px system-ui;background:'+['#ddebf1','#ffffff','#def4ec'][i],grid);
        for(const [j,value] of row.entries()) make('span',value,j===4 && i?'color:'+(i===1?'#95480a':'#08695e'):'',line);
    }
    make('div','∞ marks a task that did not finish within budget. Actual spending was finite.','font:bold 25px system-ui;color:#944908',pane);
    make('p','Cost per completed task includes all attempts through the model checkpoint.','font-size:23px;margin:13px 0',pane);
    make('small','Metric adapted from Tahat et al., DASC 2026, §V, Eq. 8    •    SNG accounting, 16 Dec 2026    •    Illustrative USD','font-size:18px;color:#446175',pane);
    focus=grid;
} else if (view === 'overview') {
    focus = one(cue.target || '.metrics');
} else if (view === 'impact') {
    one('#impact summary').click();
    focus = scroll = one('#impact h3');
} else if (view === 'chart') {
    one('#plots').click();
    focus = scroll = named('#charts h2', cue.focus);
} else if (view === 'filter') {
    focus = one('select');
    focus.value = cue.focus;
    focus.dispatchEvent(new Event('change'));
    if (focus.value !== cue.focus) throw Error('Missing filter');
    scroll = one('tbody:not([hidden])');
} else if (view === 'expand') {
    one('#expand').click();
    focus = one('#expand');
    scroll = one('tbody:not([hidden])');
} else {
    const button = row();
    if (!button) throw Error('Missing row ' + cue.focus);
    const group = button.closest('tbody');
    if (view === 'search') {
        const input = one('input[type=search]');
        input.value = cue.focus;
        input.dispatchEvent(new Event('input'));
        if (cue.target === 'clear') {
            input.value = '';
            input.dispatchEvent(new Event('input'));
        }
        focus = cue.target === 'compare' ? one('a.compare', group) : input;
        scroll = null;
        window.scrollTo(0, Math.max(0, scrollY + input.getBoundingClientRect().top - 100));
    } else if (view === 'collapsed') {
        focus = button;
    } else {
        button.click();
        focus = button;
    }
    scroll = group;
    const buttons = Array.from(group.querySelectorAll('button.preview'));
    const item = buttons[cue.item || 0];
    if (view === 'preview') {
        item.click();
        const modal = one('dialog');
        modal.style.cssText = 'width:1320px;max-height:610px;margin-top:50px';
        const body = one('#fileBody');
        body.style.maxHeight = '500px';
        focus = one('.focusLine', body);
        if (!focus) throw Error('Missing preview source line');
        body.scrollTop += focus.getBoundingClientRect().top - body.getBoundingClientRect().top - 40;
        make('style','dialog::backdrop{background:#102e47ed}', '',modal);
        footerRoot = modal;
        scroll = null;
    } else if (view === 'action') {
        focus = cue.target === 'preview' ? item : one(cue.target === 'compare' ? 'a.compare' : 'a[title="CodeIVE"]',item.closest('.artifact'));
    } else if (view === 'pair') {
        const pair = one('a.compare',group);
        if (!pair || !buttons[1].closest('.artifact').contains(pair)) throw Error('Missing paired comparison');
        const pane = make('div','', 'position:fixed;inset:0;background:#eef4f7;z-index:50;padding:62px 3%');
        make('div','COMPARE    /    SOURCE EXCERPTS     •     SNG_Software.sysml','font-size:19px;font-weight:bold;letter-spacing:2px;color:#14675e',pane);
        make('h1',cue.focus,'font-size:37px;color:#142f48;margin-bottom:30px',pane);
        const grid = make('div','','display:grid;grid-template-columns:1fr 1fr;gap:20px',pane);
        for(let i=0; i<2; i++) {
            const b=buttons[i], line=Number(b.dataset.line);
            const source=Array.from(document.querySelectorAll('template[data-path]')).find(t=>t.dataset.path===b.dataset.path).content;
            const col=make('div','', 'min-width:0;background:white;padding:24px;border-top:5px solid '+(i?'#008573':'#336393'),grid);
            make('strong',b.closest('.artifact').querySelector('b').textContent.replace('↗','')+'  ·  Line '+line,'font: bold 23px system-ui',col);
            const lines=[];
            for(let j=0;j<12;j++) {
                const text=one('[data-line="'+(line+j)+'"]',source).textContent;
                lines.push(text);
                if(text.trim().endsWith(';'))break;
            }
            if(!lines[0].includes(cue.expect)) throw Error('Unexpected source pair');
            const indent=Math.min(...lines.map(s=>s.search(/\S/)));
            lines.forEach((s,j)=>make('div',s.slice(indent),'font: 17px/1.65 monospace;white-space:pre-wrap;overflow-wrap:anywhere;background:'+(s.includes('100')&&j?'#fff0b7':'transparent'),col));
        }
        make('p','Paired source excerpts from the dashboard previews. Indentation reduced to fit.','font-size:18px;color:#446075',pane);
        focus = grid;
        scroll = null;
    }
}
if(!focus || !focus.offsetHeight) throw Error('Missing control in '+view);
if(!document.body.innerText.includes(cue.expect)) throw Error('Evidence missing: '+cue.expect);
if(scroll) {
    scroll.scrollIntoView({block:'start',behavior:'instant'});
    window.scrollBy(0,-155);
}
if(!['editor','capture','budget','pair'].includes(view)) {
    focus.style.outline='4px solid #df7b10';
    focus.style.outlineOffset='4px';
    focus.style.borderRadius='4px';
}
const footer=make('div','','position:fixed;bottom:0;left:0;width:100vw;z-index:1000;background:#102e47;color:white;padding:21px 54px;display:flex;align-items:center;gap:44px;height:146px;box-sizing:border-box;border-top:4px solid #38c8ab',footerRoot);
const tag=make('div','','flex:0 0 232px',footer);
make('div',cue.speaker.toUpperCase(),'font:bold 19px system-ui;letter-spacing:2px;color:'+(cue.speaker==='Guide'?'#86edd9':'#ffd789'),tag);
make('div',chapter,'font:17px system-ui;margin-top:5px',tag);
make('div','SCRIPTED  ·  AI VOICES','font:12px system-ui;letter-spacing:1px;margin-top:9px;color:#bed3e0',tag);
const caption=make('div',cue.text,'font:26px/1.32 system-ui;max-width:1160px',footer);
make('div','','position:absolute;top:-4px;left:0;height:4px;background:#ffbf63;width:'+(100*number/total)+'%',footer);
const rect=focus.getBoundingClientRect();
if(rect.top<0 || rect.top>=footer.getBoundingClientRect().top || caption.offsetHeight>110) throw Error('Off-screen cue '+number);
return document.title;
