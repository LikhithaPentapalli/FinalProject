import React, {useEffect, useRef, useState} from 'react';
import { createRoot } from 'react-dom/client';
import { Mic, Square, RotateCcw, Sparkles, Brain, Shuffle, MessageCircle, Play, AlertTriangle, CheckCircle2 } from 'lucide-react';
import './styles.css';

const API = 'http://localhost:8000';

const prompts = [
  'Is convenience making people less patient?',
  'Explain what happens after you type a URL into a browser.',
  'Should AI tools be allowed in college assignments?',
  'Explain a concept you learned recently to a 12-year-old.',
  'Why do databases need indexes?'
];

function rmsMetrics(audioBuffer){
  const data = audioBuffer.getChannelData(0);
  const sr = audioBuffer.sampleRate;
  const frame = Math.max(1, Math.floor(sr * 0.05));
  const rms = [];
  for(let i=0;i<data.length;i+=frame){
    let sum=0, n=Math.min(frame,data.length-i);
    for(let j=0;j<n;j++){ const v=data[i+j]; sum += v*v; }
    rms.push(Math.sqrt(sum/n));
  }
  const sorted=[...rms].sort((a,b)=>a-b);
  const noise=sorted[Math.floor(sorted.length*0.2)] || 0;
  const threshold=Math.max(noise*2.2, 0.008);
  const silent=rms.map(v=>v<threshold);
  const duration=audioBuffer.duration;
  let silenceFrames=silent.filter(Boolean).length;
  let longPauses=0, longest=0, run=0;
  for(const s of silent){
    if(s) run++; else { if(run*0.05>=0.7) longPauses++; longest=Math.max(longest,run*0.05); run=0; }
  }
  longest=Math.max(longest,run*0.05); if(run*0.05>=0.7) longPauses++;
  const mean=rms.reduce((a,b)=>a+b,0)/Math.max(rms.length,1);
  const variance=rms.reduce((a,b)=>a+(b-mean)**2,0)/Math.max(rms.length,1);
  return {
    duration_seconds: Math.round(duration*10)/10,
    silence_ratio: Math.round((silenceFrames/Math.max(rms.length,1))*1000)/1000,
    long_pause_count: longPauses,
    longest_pause_seconds: Math.round(longest*10)/10,
    mean_energy: Math.round(mean*10000)/10000,
    energy_variation: Math.round(Math.sqrt(variance)*10000)/10000
  };
}

function App(){
  const [mode,setMode]=useState('free_yap');
  const [topic,setTopic]=useState('');
  const [recording,setRecording]=useState(false);
  const [elapsed,setElapsed]=useState(0);
  const [blob,setBlob]=useState(null);
  const [audioUrl,setAudioUrl]=useState('');
  const [metrics,setMetrics]=useState(null);
  const [result,setResult]=useState(null);
  const [loading,setLoading]=useState(false);
  const [error,setError]=useState('');
  const recorderRef=useRef(null); const chunksRef=useRef([]); const timerRef=useRef(null);

  useEffect(()=>()=>{ if(audioUrl) URL.revokeObjectURL(audioUrl); clearInterval(timerRef.current); },[audioUrl]);

  async function start(){
    setError(''); setResult(null); setBlob(null); setMetrics(null); setElapsed(0);
    const stream=await navigator.mediaDevices.getUserMedia({audio:true});
    const rec=new MediaRecorder(stream); chunksRef.current=[]; recorderRef.current=rec;
    rec.ondataavailable=e=>{ if(e.data.size) chunksRef.current.push(e.data); };
    rec.onstop=async()=>{
      stream.getTracks().forEach(t=>t.stop());
      const b=new Blob(chunksRef.current,{type:rec.mimeType || 'audio/webm'}); setBlob(b);
      if(audioUrl) URL.revokeObjectURL(audioUrl); setAudioUrl(URL.createObjectURL(b));
      try{
        const ab=await b.arrayBuffer(); const ctx=new AudioContext(); const decoded=await ctx.decodeAudioData(ab.slice(0));
        setMetrics(rmsMetrics(decoded)); await ctx.close();
      }catch(e){ setError('Recording saved, but local waveform analysis failed in this browser.'); }
    };
    rec.start(250); setRecording(true); timerRef.current=setInterval(()=>setElapsed(x=>x+1),1000);
  }
  function stop(){ recorderRef.current?.stop(); setRecording(false); clearInterval(timerRef.current); }
  function randomize(){ setTopic(prompts[Math.floor(Math.random()*prompts.length)]); }

  async function analyze(){
    if(!blob || !metrics || !topic.trim()) return;
    setLoading(true); setError('');
    try{
      const fd=new FormData();
      fd.append('audio',blob,'yap.webm'); fd.append('topic',topic); fd.append('mode',mode); fd.append('audio_metrics',JSON.stringify(metrics));
      const r=await fetch(`${API}/analyze`,{method:'POST',body:fd});
      const data=await r.json(); if(!r.ok) throw new Error(data.detail || 'Analysis failed'); setResult(data);
    }catch(e){ setError(e.message); } finally{ setLoading(false); }
  }

  const d=result?.deterministic, a=result?.analysis;
  return <main className="page">
    <section className="hero">
      <div className="scribble">your personal speaking gym</div>
      <h1>Yap. Notice. Fix. Yap again.</h1>
      <p>Pick anything you want to talk about. We analyse how you spoke and, when it matters, whether what you said was actually correct.</p>
    </section>

    <section className="modeRow">
      <button className={mode==='free_yap'?'mode active':'mode'} onClick={()=>setMode('free_yap')}><MessageCircle/> <b>Free Yap</b><span>your topic, your rules</span></button>
      <button className={mode==='knowledge_yap'?'mode active':'mode'} onClick={()=>setMode('knowledge_yap')}><Brain/> <b>Knowledge Yap</b><span>test what you really know</span></button>
      <button className={mode==='random_yap'?'mode active':'mode'} onClick={()=>{setMode('random_yap');randomize();}}><Shuffle/> <b>Random Yap</b><span>no preparation, good luck</span></button>
    </section>

    <section className="paper setup">
      <label>{mode==='knowledge_yap'?'What do you want to explain?':'What are we yapping about?'}</label>
      <div className="topicLine"><textarea value={topic} onChange={e=>setTopic(e.target.value)} placeholder="Type any topic or question…"/><button onClick={randomize} className="dice" title="Give me a prompt">🎲</button></div>
    </section>

    <section className="recorder paper">
      <div className={recording?'orb live':'orb'}><Mic size={38}/></div>
      <div className="timer">{String(Math.floor(elapsed/60)).padStart(2,'0')}:{String(elapsed%60).padStart(2,'0')}</div>
      {!recording ? <button className="primary" disabled={!topic.trim()} onClick={start}><Mic/> Start yapping</button> : <button className="danger" onClick={stop}><Square/> Finish</button>}
      {audioUrl && !recording && <div className="replay"><audio controls src={audioUrl}/><button className="ghost" onClick={()=>{setBlob(null);setAudioUrl('');setMetrics(null);setResult(null)}}><RotateCcw/> Record again</button></div>}
      {metrics && <div className="miniMetrics"><span>{metrics.duration_seconds}s</span><span>{Math.round(metrics.silence_ratio*100)}% silence</span><span>{metrics.long_pause_count} long pauses</span></div>}
      {blob && metrics && !result && <button className="analyze" onClick={analyze} disabled={loading}><Sparkles/>{loading?'Analysing your yap…':'Analyse my yap'}</button>}
      {error && <p className="error"><AlertTriangle size={18}/>{error}</p>}
    </section>

    {result && <section className="report">
      <div className="reportHead"><span className="scribble">your yap report</span><h2>{a.summary}</h2></div>
      <div className="scoreStrip">
        <div><b>{d.wpm}</b><span>words/min</span></div><div><b>{d.filler_total}</b><span>fillers</span></div><div><b>{d.long_pause_count}</b><span>long pauses</span></div><div><b>{Math.round((1-d.silence_ratio)*100)}%</b><span>speaking time</span></div>
      </div>
      <div className="grid">
        {Object.entries(a.expression).map(([k,v])=><article className="feedback" key={k}><div className="scoreCircle">{v.score}</div><h3>{k}</h3><p>{v.feedback}</p></article>)}
      </div>
      {a.knowledge.enabled && <article className="knowledge paper"><div className="knowledgeScores"><div><b>{a.knowledge.correctness_score}</b><span>correctness</span></div><div><b>{a.knowledge.completeness_score}</b><span>completeness</span></div></div><p>{a.knowledge.feedback}</p>{a.knowledge.misconceptions.length>0 && <div className="warning"><AlertTriangle/> <div><b>Fix these misconceptions</b>{a.knowledge.misconceptions.map(x=><p key={x}>{x}</p>)}</div></div>}{a.knowledge.correct_points.length>0 && <div className="good"><CheckCircle2/> <div><b>You got these right</b>{a.knowledge.correct_points.map(x=><p key={x}>{x}</p>)}</div></div>}{a.knowledge.missing_concepts.length>0 && <div className="note"><b>Worth adding next time:</b> {a.knowledge.missing_concepts.join(' · ')}</div>}</article>}
      <article className="coach paper"><span className="scribble">🎯 next attempt</span><h2>{a.coaching.next_attempt_instruction}</h2><p><b>Speaking:</b> {a.coaching.primary_speaking_issue}</p><p><b>Content:</b> {a.coaching.primary_content_issue}</p>{a.knowledge.enabled && <p><b>Knowledge:</b> {a.coaching.primary_knowledge_issue}</p>}<div className="goals">{a.coaching.retry_goals.map(g=><span key={g}>{g}</span>)}</div><button className="primary" onClick={()=>{setResult(null);setBlob(null);setAudioUrl('');setMetrics(null);setElapsed(0);window.scrollTo({top:0,behavior:'smooth'})}}><RotateCcw/> Retry same topic</button></article>
      <details className="transcript"><summary>Read transcript</summary><p>{result.transcript}</p></details>
    </section>}
  </main>
}
createRoot(document.getElementById('root')).render(<App/>);
