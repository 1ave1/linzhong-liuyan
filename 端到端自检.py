# -*- coding: utf-8 -*-
"""端到端仿真自检 —— 中文版识别管线是否真的работает。

做法：
  1. 从游戏里取出真实的 analyze() / nameMatch() / recognize()
  2. 用「合成笔迹」模拟玩家写出一个名字：
       · 取每个字的模板字形，抽出笔画骨架（用轮廓追踪近似）
       · 按字格排布，加抖动/变形/缺失
  3. 喂进 analyze()，检查：
       · isOdai 是否为 true（认出是题面）
       · 解読率 score
       · 有没有误判冤罪

  这一步能抓到「数据换了但管线没跟上」的所有问题。

用法：
    python 端到端自检.py
    # 浏览器打开 http://127.0.0.1:8899/_probe_e2e.html
"""
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "index.html")
OUT = os.path.join(HERE, "_probe_e2e.html")

PATCH_ANCHOR = ("if (/[?&]debug/.test(location.search)) { window.__recognize = recognize; "
                "window.__nameMatch = nameMatch; window.__suspects = i => suspectsOf(STAGES[i]); }")
PATCH = (
    "window.__analyze = analyze; window.__nameMatch = nameMatch; window.__suspects = suspectsOf; "
    "window.__STAGES = STAGES; window.__KANJI_STROKES = KANJI_STROKES; "
    "window.__candidatesOf = candidatesOf; window.__RECOG_STYLES = RECOG_STYLES; "
    "window.__box0 = box0; window.__boxAdd = boxAdd; window.__fitter = fitter; "
    "window.__featureOf = featureOf; window.__newPlanes = newPlanes; window.__addDir = addDir; "
    "window.__dot256 = dot256; window.__simTo = simTo; window.__tpl = templateFeature; "
    "window.__strokesOf = strokesOf;"
    # 暴露模块级状态 + 初始化（setup() 给 base/brush/W 赋值；analyze() 依赖它们）
    "window.__setup = setup; window.__getState = () => ({base, brush, W, H, M, DPR});"
    "window.__setState = (st, nm) => { strokes = st; odai = nm; odaiStrokes = strokesOf(nm); "
    "customStage = null; stageIdx = window.__curStage || 0; "
    "view.maxD = 0; view.A = 0; };"
)

PROBE_JS = r"""
(function(){
const log=s=>{const el=document.getElementById('out');if(el)el.textContent+=s+'\n';};
const out=[]; const push=s=>{out.push(s);log(s);};
function mulberry(seed){return function(){seed|=0;seed=seed+0x6D2B79F5|0;let t=Math.imul(seed^seed>>>15,1|seed);t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296;};}

/* ---- 从字模里抽出笔画骨架（简单细化 + 连通）----
   目标不是完美还原笔顺，只要得到「一条条笔画的中心线」，让识别器有东西可比。 */
const S=128;
const tctx=(()=>{const c=document.createElement('canvas');c.width=c.height=S;
  return c.getContext('2d',{willReadFrequently:true});})();

function alphaOf(ch,fontFn){
  const g=tctx;g.clearRect(0,0,S,S);g.fillStyle='#000';g.textAlign='center';g.textBaseline='middle';
  g.font=fontFn(S*0.8);g.fillText(ch,S/2,S/2);
  const d=g.getImageData(0,0,S,S).data;
  const A=new Float32Array(S*S);
  for(let i=0;i<S*S;i++) A[i]=d[i*4+3]/255;
  return A;
}
// Zhang-Suen 细化
function thin(A){
  const a=Float32Array.from(A);
  const idx=(x,y)=>y*S+x;
  const get=(x,y)=>(x<0||y<0||x>=S||y>=S)?0:a[idx(x,y)];
  let changed=true,guard=0;
  while(changed&&guard++<40){
    changed=false;
    for(let pass=0;pass<2;pass++){
      const rm=[];
      for(let y=1;y<S-1;y++)for(let x=1;x<S-1;x++){
        if(get(x,y)<0.5) continue;
        const p2=get(x,y-1),p3=get(x+1,y-1),p4=get(x+1,y),p5=get(x+1,y+1),
              p6=get(x,y+1),p7=get(x-1,y+1),p8=get(x-1,y),p9=get(x-1,y-1);
        const B=p2+p3+p4+p5+p6+p7+p8+p9;
        if(B<2||B>6) continue;
        const seq=[p2,p3,p4,p5,p6,p7,p8,p9,p2];
        let A=0;for(let i=0;i<8;i++)if(seq[i]===0&&seq[i+1]===1)A++;
        if(A!==1) continue;
        if(pass===0){ if(p2*p4*p6!==0)continue; if(p4*p6*p8!==0)continue; }
        else { if(p2*p4*p8!==0)continue; if(p2*p6*p8!==0)continue; }
        rm.push(idx(x,y));
      }
      for(const i of rm) a[i]=0;
      if(rm.length)changed=true;
    }
  }
  return a;
}
// 抽取骨架端点，做简单路径追踪 → 一组笔画折线
function strokesOfSkeleton(a){
  const idx=(x,y)=>y*S+x;
  const on=(x,y)=>x>=0&&y>=0&&x<S&&y<S&&a[idx(x,y)]>0.4;
  // 找端点和交叉点
  const deg=(x,y)=>{let c=0;for(const [dx,dy] of [[1,0],[-1,0],[0,1],[0,-1]])if(on(x+dx,y+dy))c++;return c;};
  const starts=[];
  for(let y=1;y<S-1;y++)for(let x=1;x<S-1;x++) if(on(x,y)&&deg(x,y)===1) starts.push([x,y]);
  const visited=new Set();
  const strokes=[];
  const key=(x,y)=>idx(x,y);
  for(const st of starts){
    if(visited.has(key(st[0],st[1])))continue;
    const path=[st]; visited.add(key(st[0],st[1]));
    let cx=st[0],cy=st[1],prev=null;
    for(let step=0;step<S*S;step++){
      let nxt=null;
      const cand=[[1,0],[-1,0],[0,1],[0,-1]];
      for(const [dx,dy] of cand){
        const nx=cx+dx,ny=cy+dy;
        if(!on(nx,ny))continue;
        if(prev&&prev[0]===nx&&prev[1]===ny)continue;
        if(visited.has(key(nx,ny))&&!(dx===0&&dy===0)) {
          // 允许回到已访问点（交叉点）
        }
        nxt=[nx,ny];break;
      }
      if(!nxt)break;
      if(visited.has(key(nxt[0],nxt[1]))) { path.push(nxt); break; }
      visited.add(key(nxt[0],nxt[1])); path.push(nxt);
      prev=[cx,cy]; cx=nxt[0]; cy=nxt[1];
      if(deg(cx,cy)>=3) break;
    }
    if(path.length>=3) strokes.push(path);
  }
  return strokes;
}

/* ---- 合成一个名字的笔迹 ---- */
function synthName(name, opt){
  const rng=mulberry(opt.seed||12345);
  const styles=window.__RECOG_STYLES;
  const chars=[...name];
  const cw=opt.charSize||150;          // 每字格边长（屏幕像素）
  const gap=opt.gap||cw*0.12;
  const totalW=chars.length*cw+(chars.length-1)*gap;
  const startX=opt.x0||100, startY=opt.y0||200;
  const strokes=[];
  const perChar=[];
  for(let ci=0;ci<chars.length;ci++){
    const ch=chars[ci];
    const st=styles[opt.styleIdx||0];
    const A=alphaOf(ch,st.font);
    const sk=strokesOfSkeleton(thin(A));
    const cx0=startX+ci*(cw+gap), cy0=startY;
    const sc=cw/S;
    const mine=[];
    for(const path of sk){
      const pts=[];
      for(const [px,py] of path){
        let x=cx0+px*sc, y=cy0+py*sc;
        if(opt.jitter){ x+=(rng()-0.5)*opt.jitter; y+=(rng()-0.5)*opt.jitter; }
        pts.push({x,y,sx:x,sy:y});
      }
      // 补间，让笔画连续
      const dense=[];
      for(let i=0;i<pts.length-1;i++){
        const a=pts[i],b=pts[i+1];
        const d=Math.hypot(b.x-a.x,b.y-a.y);
        const n=Math.max(1,Math.round(d/6));
        for(let k=0;k<n;k++){const t=k/n;dense.push({x:a.x+(b.x-a.x)*t,y:a.y+(b.y-a.y)*t,sx:a.x+(b.x-a.x)*t,sy:a.y+(b.y-a.y)*t});}
      }
      if(dense.length>=2){ strokes.push(dense); mine.push(dense); }
    }
    perChar.push(mine);
    if(opt.dropChar!==undefined&&ci===opt.dropChar) { /* 模拟漏写一个字 */ }
  }
  // 漏字：把该字的笔画删掉
  if(opt.dropChar!==undefined){
    // 重新算：直接过滤属于该字的笔画（这里用范围判断）
    const inRange=strokes.filter(s=>{const cx=s[0].x; return !(cx>=startX+opt.dropChar*(cw+gap)-10 && cx<=startX+(opt.dropChar+1)*(cw+gap)+10);});
    return inRange;
  }
  return strokes;
}

/* ---- 喂给 analyze() ---- */
function runCase(name, opt){
  const st=window.__STAGES[opt.stageIdx];
  window.__curStage=opt.stageIdx;
  const st2=synthName(name,opt);
  window.__setState(st2,name);
  return window.__analyze();
}

// 暴露 analyze 需要的全局
push('准备中...');
push('候选集字数：'+Object.keys(window.__KANJI_STROKES).length);
push('');

/* ---- 主测试 ---- */
const ST=window.__STAGES;
const totals=[];

// 初始化画布尺寸（analyze() 依赖 base/brush，setup() 负责赋值）
try{
  window.__setup();
  const st0=window.__getState();
  push('初始化: base='+st0.base+'  brush='+st0.brush+'  W='+st0.W+'  H='+st0.H);
}catch(e){ push('setup() 失败: '+e.message); }
push('');

for(let si=0;si<ST.length;si++){
  const st=ST[si];
  const names=st.odai.map(o=>typeof o==='string'?o:o[0]);
  // 每关抽 6 个名字测试（太多会慢）
  const pick=[];
  for(let i=0;i<Math.min(6,names.length);i++) pick.push(names[i*Math.floor(names.length/6)]);
  push('########## '+st.name+'（'+names.length+' 个名字，抽测 '+pick.length+' 个）##########');
  let ok=0,framed=0,sumScore=0;
  const detail=[];
  for(const nm of pick){
    try{
      const r=runCase(nm,{stageIdx:si,seed:1000+si*77+nm.length,charSize:150,jitter:3});
      sumScore+=r.score;
      const isOk=r.score>=40&&!r.framed;
      if(isOk)ok++; if(r.framed)framed++;
      detail.push('  '+nm+'  score='+r.score+'  framed='+r.framed+'  解読='+(r.decoded||r.guess||'-'));
    }catch(e){
      detail.push('  '+nm+'  ERROR: '+e.message);
    }
  }
  detail.forEach(d=>push(d));
  push('  → 识别成功 '+ok+'/'+pick.length+'，冤罪 '+framed+' 个，平均分 '+(sumScore/pick.length).toFixed(0));
  push('');
  totals.push({name:st.name,ok,n:pick.length,framed,avg:sumScore/pick.length});
}

push('########## 汇总 ##########');
let allOk=0,allN=0;
for(const t of totals){allOk+=t.ok;allN+=t.n;push('  '+t.name+'  '+t.ok+'/'+t.n+'  冤罪'+t.framed+'  均分'+t.avg.toFixed(0));}
push('  总计 '+allOk+'/'+allN+'  ('+(allOk/allN*100).toFixed(1)+'%)');
document.title='DONE';
})();
"""


def main():
    src = os.path.join(HERE, "index.html")
    out = os.path.join(HERE, "_probe_e2e.html")
    args = sys.argv[1:]
    if "--src" in args:
        src = os.path.join(HERE, args[args.index("--src") + 1])
    if "--out" in args:
        out = os.path.join(HERE, args[args.index("--out") + 1])

    with io.open(src, encoding="utf-8") as fh:
        raw = fh.read()
    if PATCH_ANCHOR not in raw:
        raise SystemExit("找不到 debug 暴露行")
    patched = raw.replace(PATCH_ANCHOR, PATCH_ANCHOR + "\n" + PATCH, 1)
    ui = ('<div style="position:fixed;inset:0;background:#111;color:#eee;z-index:99999;'
          'overflow:auto;padding:16px;font-family:system-ui">'
          '<h3 style="margin:0 0 10px">端到端仿真自检</h3>'
          '<pre id="out" style="background:#1c1c1c;padding:12px;white-space:pre-wrap;'
          'font-size:11px;line-height:1.5;border-radius:8px;max-height:80vh;overflow:auto">运行中...</pre></div>')
    patched = patched.replace("</body>", ui + "<script>" + PROBE_JS + "</script>\n</body>", 1)
    with io.open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(patched)
    print("✓ %s  (源: %s)" % (os.path.basename(out), os.path.basename(src)))


if __name__ == "__main__":
    main()
