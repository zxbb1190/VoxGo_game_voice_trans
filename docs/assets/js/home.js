'use strict';
const $ = s => document.querySelector(s);
const $$ = s => Array.from(document.querySelectorAll(s));
const hamburger = $('.hamburger'), nav = $('nav'), locale = $('#locales');
function setMenu(open) {
  nav.classList.toggle('open', open);
  hamburger.setAttribute('aria-expanded', open);
  hamburger.setAttribute('aria-label', open ? hamburger.dataset.close : hamburger.dataset.open);
  hamburger.querySelector('use').setAttribute('href', open ? '#close' : '#menu');
}
hamburger.onclick = () => setMenu(!nav.classList.contains('open'));
document.addEventListener('click', e => {
  if (!hamburger.contains(e.target)) setMenu(false);
  if (!locale.contains(e.target) || e.target.closest('a')) locale.open = false;
});
document.addEventListener('keydown', e => {
  if (e.key !== 'Escape') return;
  if (locale.open) locale.querySelector('summary').focus();
  if (nav.classList.contains('open')) hamburger.focus();
  setMenu(false);
  locale.open = false;
});
matchMedia('(max-width:840px)').addEventListener('change', () => setMenu(false));

// This is a recorded demonstration. It never captures audio or calls a translation service.
const cues = $$('#movie [data-start]').map(row => ({
  row, start: Number(row.dataset.start), translation: row.querySelector('strong'),
  original: row.querySelector('span').textContent
}));
const audio = $('audio'), track = $('.track input'), play = $('button.play');
const peaks = [2,2,25,36,40,15,21,39,25,14,20,16,27,23,14,10,26,19,26,20,7,5,3,3,2,2,2,2,2,3,27,29,29,27,18,35,21,11,28,18,23,27,18,23,10,22,7,6,3,3,2,3,3,3,3,2,2,8,13,28,15,19,28,16,11,10,4,3,3,3,3,25,33,36,26,25,26,28,7,20,16,6,4,3,2,2,2,2,2,2];
const samples = $('.samples');
peaks.forEach((height,i) => {
  const rect = document.createElementNS('http://www.w3.org/2000/svg','rect');
  rect.setAttribute('x', i * 4);
  rect.setAttribute('width', 2.15);
  rect.setAttribute('y', (44-height)/2);
  rect.setAttribute('height',height);
  rect.setAttribute('rx',1);
  samples.append(rect);
});
let lineIndex=-1;
function renderFrame(t) {
  const pos = Math.min(10,Math.max(t,0));
  track.value = pos;
  track.setAttribute('aria-valuetext',pos.toFixed(1)+' / 10 s');
  $('.timer span').textContent = '0:'+String(Math.floor(pos)).padStart(2,'0');
  Array.from(samples.children).forEach((bar,i) => {
    bar.setAttribute('fill', i < pos * 9 ? '#88ffde' : '#668682');
  });
  const ix = cues.filter(cue => cue.start <= pos).length - 1;
  if (lineIndex === ix) return;
  lineIndex = ix;
  cues.forEach((cue,i) => {cue.row.hidden = i !== ix;});
  $$('.lines').forEach(list => {
    list.replaceChildren();
    for (let i=0; i<=ix; i++) {
      const p=document.createElement('p'), en=document.createElement('small');
      p.lang=cues[i].translation.lang;
      p.textContent=cues[i].translation.textContent;
      en.lang='en'; en.textContent=cues[i].original;
      p.append(en); list.append(p);
    }
  });
}
function reflectPlaying(active) {
  const words = play.dataset;
  const label = active ? words.pause : audio.ended ? words.replay : audio.currentTime>0 ? words.resume : words.play;
  play.querySelector('use').setAttribute('href',active ? '#pause' : '#play');
  play.querySelector('.play-label').textContent = label;
  play.setAttribute('aria-label', label + ' · ' + words.voice);
  play.title = label + ' · ' + words.voice;
}
async function togglePlay() {
  if (!audio.paused) { audio.pause(); return; }
  if (audio.ended || audio.currentTime>=10) audio.currentTime=0;
  try { await audio.play(); } catch { $('.play-label').textContent=play.dataset.retry; }
}
play.onclick=togglePlay;
audio.onplay=()=>reflectPlaying(true);
audio.onpause=()=>reflectPlaying(false);
audio.onended=()=>{renderFrame(10); reflectPlaying(false)};
audio.ontimeupdate=()=>renderFrame(audio.currentTime);
// Some static hosts deliver the whole MP3 without accepting byte ranges.
// Use a local copy only on such a host, and only when the listener seeks.
let localClip, seekRequest = 0;
track.oninput=async ()=>{
  const pos = Number(track.value), request = ++seekRequest;
  const playing = !audio.paused;
  renderFrame(pos);
  if (!audio.seekable.length || audio.seekable.end(0) < pos) {
    try {
      localClip ??= fetch(audio.src).then(response => {
        if (!response.ok) throw new Error('Audio unavailable');
        return response.blob();
      }).then(blob => URL.createObjectURL(blob));
      const url = await localClip;
      if (request !== seekRequest) return;
      if (audio.src !== url) audio.src = url;
    } catch {
      localClip = null;
      renderFrame(audio.currentTime);
      return;
    }
  }
  audio.currentTime=pos;
  if (playing && audio.paused && pos < 10) await togglePlay();
  reflectPlaying(!audio.paused);
};
renderFrame(0);
reflectPlaying(false);

function wireChoice(group,feature){
  const buttons=$$(group+' button');
  for(const button of buttons){
    button.addEventListener('click',()=>{
      for(const other of buttons){
        const active=other===button;
        const panel=document.getElementById(other.getAttribute('aria-controls'));
        other.setAttribute('aria-pressed',active);
        panel.hidden=!active;
        panel.classList.toggle('animated',active);
        if(feature) other.nextElementSibling.hidden=!active;
      }
    });
  }
}
wireChoice('.modes',false);
wireChoice('.feature-list',true);
const modal=$('dialog');
$('.zoom').onclick=()=>{
  const screenshot=$('.shot:not([hidden]) img');
  modal.querySelector('img').src=screenshot.src;
  modal.querySelector('img').alt=screenshot.alt;
  modal.showModal();
};
modal.querySelector('button').onclick=()=>modal.close();
modal.onclick=e=>{if(e.target===modal)modal.close()};

const source=$('#source'),target=$('#target');
let from=source.value, to=target.value;
function updatePair(changed) {
  if (source.value===target.value) {
    if (changed===source) target.value=from;
    else source.value=to;
  }
  from=source.value;
  to=target.value;
  const offline=['en','zh'].includes(from) && ['en','zh'].includes(to);
  $('#offline').hidden=!offline;
  $('#online').hidden=offline;
}
source.onchange=()=>updatePair(source);
target.onchange=()=>updatePair(target);
$('#swapBtn').onclick=()=>{source.value=to;target.value=from;updatePair()};
updatePair();

// Keep previously shared links useful after the homepage redesign.
function followSection() {
  const section = document.getElementById(location.hash.slice(1));
  if (section?.matches('main details')) section.open = true;
  if (section?.id === 'app-audio') section.click();
}
window.addEventListener('hashchange',followSection);
followSection();
for (const link of $$('a[data-community]')) {
  link.addEventListener('click', () => window._hmt?.push(['_trackEvent', 'community', 'click', link.dataset.community]));
}
