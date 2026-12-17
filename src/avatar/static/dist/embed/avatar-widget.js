function u() {
  return {
    state: "idle",
    seq: -1,
    last_message_id: null,
    mood: [],
    speech: null,
    chips: [],
    detail: null,
    run_title: null,
    reaction: null,
    reactions: [],
    source: null,
    closed: !1,
    bye_reason: null,
    messages: 0,
    updated_at: null
  };
}
function f(t, e) {
  const a = Array.from(t);
  return a.length <= e ? t : a.slice(0, e).join("");
}
function b(t, e, a) {
  return f(t + e, a);
}
function y(t, e) {
  if (e === null)
    return null;
  const a = e.text, o = e.lang ?? null;
  if (e.mode === "replace")
    return { text: f(a, 2e3), lang: o, final: !1 };
  if (e.mode === "append") {
    const s = t ?? { text: "", lang: null, final: !1 };
    return {
      text: b(s.text, a, 2e3),
      lang: s.lang ?? o,
      final: s.final
    };
  }
  if (e.mode === "final")
    return t === null ? a === "" ? null : { text: f(a, 2e3), lang: o, final: !0 } : {
      text: a === "" ? t.text : f(a, 2e3),
      lang: o ?? t.lang,
      final: !0
    };
  throw new Error("Unknown speech mode");
}
function w(t, e, a) {
  const o = new Set(e);
  let s = t.filter((n) => !o.has(n.id));
  for (const n of a) {
    const r = {
      id: n.id,
      kind: n.kind,
      label: n.label,
      status: n.status,
      detail: n.detail ?? null
    };
    s = s.filter((c) => c.id !== r.id), s.push(r);
  }
  return s.length > 20 && (s = s.slice(s.length - 20)), s;
}
function m(t) {
  return t.map((e) => ({ ...e }));
}
function g(t) {
  return t.map((e) => ({ ...e }));
}
function F(t, e) {
  if (e.seq !== t.seq + 1)
    throw new Error("sequence_gap");
  if (e.type === "bye")
    return {
      ...t,
      seq: e.seq,
      last_message_id: e.id,
      mood: [...t.mood],
      speech: t.speech ? { ...t.speech } : null,
      chips: m(t.chips),
      reaction: t.reaction ? { ...t.reaction } : null,
      reactions: g(t.reactions),
      source: t.source ? { ...t.source } : null,
      closed: !0,
      bye_reason: e.reason ?? null,
      messages: t.messages + 1,
      updated_at: e.ts
    };
  if (e.type !== "presence" || e.state === void 0)
    throw new Error("invalid_message");
  const a = t.mood.slice(), o = "mood" in e && e.mood ? [...e.mood] : a, s = "speech" in e ? y(t.speech, e.speech ?? null) : t.speech;
  let n = m(t.chips);
  ("chips_remove" in e || "chips" in e) && (n = w(n, e.chips_remove ?? [], e.chips ?? []));
  const r = "detail" in e ? e.detail ?? null : t.detail, c = typeof e.run_title == "string" ? e.run_title : t.run_title;
  let l = t.source ? { ...t.source } : null;
  e.source && (l = { adapter: e.source.adapter, event: e.source.event ?? null });
  let p = t.reaction ? { ...t.reaction } : null;
  const d = g(t.reactions);
  if (e.reaction) {
    const h = e.reaction.name;
    p = { name: h, seq: e.seq }, d.push({ seq: e.seq, ts: e.ts, name: h });
  }
  return {
    state: e.state,
    seq: e.seq,
    last_message_id: e.id,
    mood: o,
    speech: s,
    chips: n,
    detail: r,
    run_title: c,
    reaction: p,
    reactions: d,
    source: l,
    closed: t.closed,
    bye_reason: t.bye_reason,
    messages: t.messages + 1,
    updated_at: e.ts
  };
}
function v(t, e) {
  if (e.type !== "presence" && e.type !== "bye")
    throw new Error("invalid_message");
  if (e.seq <= t.seq) {
    if (e.seq === t.seq && e.id === t.last_message_id)
      return { snapshot: t, applied: !1 };
    if (e.seq < t.seq)
      return { snapshot: t, applied: !1 };
    throw new Error("seq_conflict");
  }
  return { snapshot: F(t, e), applied: !0 };
}
const C = ["nod", "wave", "shrug", "cheer", "concern"], k = {
  idle: "Idle",
  thinking: "Thinking",
  working: "Working",
  waiting_for_approval: "Waiting for your approval",
  waiting_for_input: "Needs your answer",
  speaking: "Speaking",
  done: "Done",
  failed: "Failed",
  cancelled: "Cancelled"
}, S = {
  fixture: "Fixture · deterministic",
  "openjiuwen-scripted": "openJiuwen · scripted model",
  "openjiuwen-scripted-auto": "openJiuwen · scripted · simulated decision",
  "openjiuwen-live": "openJiuwen · live model",
  jiuwenswarm: "JiuwenSwarm · session log",
  local: "Local producer"
}, M = '.presence-face{--accent: #c9f56b;--accent-ink: #9bd13d;color:var(--accent);position:relative;width:100%;aspect-ratio:1 / 1;display:grid;place-items:center;isolation:isolate}.presence-face svg{position:relative;z-index:1;width:100%;height:100%;display:block;overflow:visible;color:var(--accent)}.presence-face[data-skin=orbit]:before{content:"";position:absolute;z-index:0;width:88%;aspect-ratio:1 / 1;left:50%;top:50%;transform:translate(-50%,-50%);border-radius:50%;background:radial-gradient(circle,currentColor 0%,currentColor 36%,transparent 70%);opacity:.13;pointer-events:none}.presence-face[data-skin=mira]:before{content:"";position:absolute;z-index:0;width:74%;aspect-ratio:1 / 1;left:50%;top:48%;transform:translate(-50%,-50%);border-radius:50%;background:radial-gradient(circle at 36% 30%,#fff9ec,#f1eadf 38%,#cfc6e8 64%,#cfc6e800 71%);opacity:.96;pointer-events:none}.presence-face .accent-fill{fill:var(--accent)}.presence-face .accent-stroke{stroke:var(--accent)}.presence-face[data-state=idle]{--accent: #c9f56b;--accent-ink: #9bd13d}.presence-face[data-state=thinking]{--accent: #b7a6ff;--accent-ink: #8d78f0}.presence-face[data-state=working]{--accent: #5ee6b0;--accent-ink: #2ec98b}.presence-face[data-state=waiting_for_approval]{--accent: #ffc24b;--accent-ink: #d99a22}.presence-face[data-state=waiting_for_input]{--accent: #7cc7ff;--accent-ink: #4ba9ee}.presence-face[data-state=speaking]{--accent: #c9f56b;--accent-ink: #9bd13d}.presence-face[data-state=done]{--accent: #5ee6b0;--accent-ink: #2ec98b}.presence-face[data-state=failed]{--accent: #ff7a7a;--accent-ink: #e25555}.presence-face[data-state=cancelled]{--accent: #8e97a8;--accent-ink: #6f7889}.presence-face .figure-inner,.presence-face .orbit-rotor,.presence-face .mira-head,.presence-face .mira-page,.presence-face .wing,.presence-face .arm,.presence-face .prop,.presence-face .sparkle,.presence-face .eyes,.presence-face .beak,.presence-face .mouth,.presence-face .cheek{transition:opacity .18s ease,transform .25s ease}.presence-face .eyes-happy,.presence-face .eyes-focus,.presence-face .eyes-worried,.presence-face[data-state=thinking] .eyes-normal,.presence-face[data-state=working] .eyes-normal,.presence-face[data-state=done] .eyes-normal,.presence-face[data-state=failed] .eyes-normal{display:none}.presence-face[data-state=thinking] .eyes-focus,.presence-face[data-state=working] .eyes-focus,.presence-face[data-state=done] .eyes-happy,.presence-face[data-state=failed] .eyes-worried{display:block}.presence-face .mouth-flat,.presence-face .mouth-talk,.presence-face[data-state=thinking] .mouth-smile,.presence-face[data-state=working] .mouth-smile,.presence-face[data-state=waiting_for_approval] .mouth-smile,.presence-face[data-state=waiting_for_input] .mouth-smile,.presence-face[data-state=speaking] .mouth-smile,.presence-face[data-state=failed] .mouth-smile,.presence-face[data-state=cancelled] .mouth-smile{display:none}.presence-face[data-state=thinking] .mouth-flat,.presence-face[data-state=working] .mouth-flat,.presence-face[data-state=waiting_for_approval] .mouth-flat,.presence-face[data-state=waiting_for_input] .mouth-flat,.presence-face[data-state=failed] .mouth-flat,.presence-face[data-state=cancelled] .mouth-flat{display:block}.presence-face[data-state=speaking] .mouth-flat{display:none}.presence-face[data-state=speaking] .mouth-talk{display:block;transform-box:fill-box;transform-origin:center}.presence-face[data-mouth="0"] .mouth-talk{transform:scaleY(.28)}.presence-face[data-mouth="1"] .mouth-talk{transform:scaleY(.55)}.presence-face[data-mouth="2"] .mouth-talk{transform:scaleY(.82)}.presence-face[data-mouth="3"] .mouth-talk{transform:scaleY(1)}.presence-face .beak-open,.presence-face[data-state=speaking] .beak-closed{display:none}.presence-face[data-state=speaking] .beak-open{display:block;transform-box:fill-box;transform-origin:center}.presence-face[data-mouth="0"] .beak-open{transform:scaleY(.55)}.presence-face[data-mouth="1"] .beak-open{transform:scaleY(.72)}.presence-face[data-mouth="2"] .beak-open{transform:scaleY(.88)}.presence-face[data-mouth="3"] .beak-open{transform:scaleY(1)}.presence-face .cheek{opacity:0}.presence-face[data-state=idle] .cheek,.presence-face[data-state=speaking] .cheek,.presence-face[data-state=done] .cheek,.presence-face[data-state=thinking] .cheek{opacity:1}.presence-face .sparkle{opacity:0}.presence-face[data-state=done] .sparkle,.presence-face .figure-inner.reaction-cheer .sparkle{opacity:1;animation:sparkle-pop .9s ease-in-out infinite alternate}.presence-face .figure-inner.reaction-cheer .sparkle-two{animation-delay:.18s}.presence-face .prop-think,.presence-face .prop-work,.presence-face .prop-approval,.presence-face .prop-input,.presence-face .prop-done,.presence-face .prop-failed,.presence-face .prop-cancel{opacity:0}.presence-face[data-state=thinking] .prop-think,.presence-face[data-state=working] .prop-work,.presence-face[data-state=waiting_for_approval] .prop-approval,.presence-face[data-state=waiting_for_input] .prop-input,.presence-face[data-state=done] .prop-done,.presence-face[data-state=failed] .prop-failed,.presence-face[data-state=cancelled] .prop-cancel{opacity:1}.presence-face[data-skin=orbit] .orbit-rotor{transform-box:view-box;transform-origin:180px 186px;animation:orbit-spin 26s linear infinite}.presence-face[data-skin=orbit] .orbit-ring{transform-box:view-box;transform-origin:180px 186px;animation:orbit-spin-reverse 40s linear infinite}.presence-face[data-skin=orbit] .figure-inner{transform-origin:50% 88%}.presence-face[data-skin=orbit] .arm-left{transform-box:view-box;transform-origin:74px 222px}.presence-face[data-skin=orbit] .arm-right{transform-box:view-box;transform-origin:286px 222px}.presence-face[data-skin=orbit] .antenna-orb{transform-box:fill-box;transform-origin:center}.presence-face[data-skin=orbit][data-state=idle] .antenna-orb{animation:orb-pulse 2.8s ease-in-out infinite}.presence-face[data-skin=orbit][data-state=thinking] .figure-inner{animation:orbit-breathe 2.4s ease-in-out infinite}.presence-face[data-skin=orbit][data-state=thinking] .antenna-orb{animation:orb-pulse 1.2s ease-in-out infinite}.presence-face[data-skin=orbit][data-state=working] .figure-inner{animation:orbit-bob 1.05s ease-in-out infinite}.presence-face[data-skin=orbit][data-state=working] .arm-left{animation:orbit-arm-left 1.05s ease-in-out infinite}.presence-face[data-skin=orbit][data-state=working] .arm-right{animation:orbit-arm-right 1.05s ease-in-out infinite}.presence-face[data-skin=orbit][data-state=working] .prop-work{animation:prop-pulse 1.05s ease-in-out infinite}.presence-face[data-skin=orbit][data-state=waiting_for_approval] .figure-inner{transform:translateY(-4px) rotate(-1.2deg)}.presence-face[data-skin=orbit][data-state=waiting_for_input] .figure-inner{transform:rotate(1.6deg)}.presence-face[data-skin=orbit][data-state=speaking] .figure-inner{animation:orbit-talk .62s ease-in-out infinite}.presence-face[data-skin=orbit][data-state=done] .figure-inner{transform:translateY(-3px)}.presence-face[data-skin=orbit][data-state=failed] .figure-inner{transform:translateY(7px)}.presence-face[data-skin=orbit][data-state=failed] .arm-left,.presence-face[data-skin=orbit][data-state=cancelled] .arm-left{transform:rotate(12deg)}.presence-face[data-skin=orbit][data-state=failed] .arm-right,.presence-face[data-skin=orbit][data-state=cancelled] .arm-right{transform:rotate(-12deg)}.presence-face[data-skin=orbit][data-state=cancelled] .figure-inner{transform:translateY(4px) scale(.98)}.presence-face[data-skin=orbit][data-state=cancelled] svg{filter:saturate(.55)}.presence-face[data-skin=mira] .figure-inner{transform-box:view-box;transform-origin:256px 440px}.presence-face[data-skin=mira] .mira-head{transform-box:view-box;transform-origin:256px 270px}.presence-face[data-skin=mira] .mira-page{transform-box:view-box;transform-origin:370px 330px}.presence-face[data-skin=mira] .wing-left{transform-box:view-box;transform-origin:165px 290px}.presence-face[data-skin=mira] .wing-right{transform-box:view-box;transform-origin:350px 290px}.presence-face[data-skin=mira] .pupil{transform-box:fill-box;transform-origin:center;transition:transform .2s ease}.presence-face[data-skin=mira][data-state=idle] .mira-tail{transform-box:view-box;transform-origin:300px 400px;animation:tail-flick 4.4s ease-in-out infinite}.presence-face[data-skin=mira][data-state=thinking] .mira-head{transform:translateY(-5px) rotate(-4deg)}.presence-face[data-skin=mira][data-state=thinking] .eyes-normal .pupil{transform:translate(-6px,-8px)}.presence-face[data-skin=mira][data-state=thinking] .mira-page{transform:translateY(8px) rotate(3deg)}.presence-face[data-skin=mira][data-state=working] .figure-inner{animation:mira-bob 1.15s ease-in-out infinite}.presence-face[data-skin=mira][data-state=working] .mira-page{animation:page-flutter 1.15s ease-in-out infinite}.presence-face[data-skin=mira][data-state=working] .wing-right{transform:rotate(-7deg)}.presence-face[data-skin=mira][data-state=waiting_for_approval] .mira-page{transform:translateY(-28px) rotate(-4deg)}.presence-face[data-skin=mira][data-state=waiting_for_approval] .wing-right{transform:rotate(-10deg)}.presence-face[data-skin=mira][data-state=waiting_for_input] .mira-head{transform:rotate(5deg) translateY(-2px)}.presence-face[data-skin=mira][data-state=waiting_for_input] .mira-page{transform:translateY(4px) rotate(4deg)}.presence-face[data-skin=mira][data-state=speaking] .mira-head{transform:translateY(-3px)}.presence-face[data-skin=mira][data-state=speaking] .mira-page{transform:translateY(10px) rotate(5deg);opacity:.9}.presence-face[data-skin=mira][data-state=done] .mira-head{transform:translateY(-4px) rotate(-2deg)}.presence-face[data-skin=mira][data-state=done] .mira-page{transform:translateY(-8px) rotate(-3deg)}.presence-face[data-skin=mira][data-state=failed] .mira-head{transform:translateY(6px) rotate(1.5deg)}.presence-face[data-skin=mira][data-state=failed] .wing-left{transform:rotate(11deg)}.presence-face[data-skin=mira][data-state=failed] .wing-right{transform:rotate(-11deg)}.presence-face[data-skin=mira][data-state=failed] .mira-page{transform:translateY(14px) rotate(6deg);opacity:.72}.presence-face[data-skin=mira][data-state=cancelled] .mira-head{transform:translateY(3px)}.presence-face[data-skin=mira][data-state=cancelled] .wing-left{transform:rotate(6deg)}.presence-face[data-skin=mira][data-state=cancelled] .wing-right{transform:rotate(-6deg)}.presence-face[data-skin=mira][data-state=cancelled] .mira-page{transform:translateY(12px) rotate(5deg);opacity:.78}.presence-face[data-skin=mira][data-state=cancelled] svg{filter:saturate(.6)}.presence-face[data-skin=orbit] .figure-inner.reaction-nod{animation:orbit-nod .62s ease-in-out 1}.presence-face[data-skin=orbit] .figure-inner.reaction-wave .arm-right{animation:orbit-wave .8s ease-in-out 1}.presence-face[data-skin=orbit] .figure-inner.reaction-shrug .arm-left{animation:orbit-shrug-left .75s ease-in-out 1}.presence-face[data-skin=orbit] .figure-inner.reaction-shrug .arm-right{animation:orbit-shrug-right .75s ease-in-out 1}.presence-face[data-skin=orbit] .figure-inner.reaction-cheer{animation:orbit-cheer .8s ease-in-out 1}.presence-face[data-skin=orbit] .figure-inner.reaction-concern{animation:orbit-concern .9s ease-in-out 1}.presence-face[data-skin=mira] .figure-inner.reaction-nod .mira-head{animation:mira-nod .62s ease-in-out 1}.presence-face[data-skin=mira] .figure-inner.reaction-wave .wing-right{animation:mira-wave .85s ease-in-out 1}.presence-face[data-skin=mira] .figure-inner.reaction-shrug .wing-left{animation:mira-shrug-left .75s ease-in-out 1}.presence-face[data-skin=mira] .figure-inner.reaction-shrug .wing-right{animation:mira-shrug-right .75s ease-in-out 1}.presence-face[data-skin=mira] .figure-inner.reaction-cheer{animation:mira-cheer .85s ease-in-out 1}.presence-face[data-skin=mira] .figure-inner.reaction-concern .mira-head{animation:mira-concern .9s ease-in-out 1}@keyframes orbit-spin{to{transform:rotate(360deg)}}@keyframes orbit-spin-reverse{to{transform:rotate(-360deg)}}@keyframes orb-pulse{0%,to{transform:scale(1)}50%{transform:scale(1.16)}}@keyframes orbit-breathe{0%,to{transform:translateY(0) scale(1)}50%{transform:translateY(-6px) scale(1.012)}}@keyframes orbit-bob{0%,to{transform:translateY(0) rotate(-.6deg)}50%{transform:translateY(-9px) rotate(.6deg)}}@keyframes orbit-arm-left{0%,to{transform:rotate(0)}50%{transform:rotate(-14deg)}}@keyframes orbit-arm-right{0%,to{transform:rotate(0)}50%{transform:rotate(14deg)}}@keyframes prop-pulse{0%,to{transform:scale(1)}50%{transform:scale(1.08)}}@keyframes orbit-talk{0%,to{transform:translateY(0) rotate(-.5deg)}50%{transform:translateY(-5px) rotate(.7deg)}}@keyframes orbit-nod{0%,to{transform:translateY(0)}35%{transform:translateY(13px)}70%{transform:translateY(-3px)}}@keyframes orbit-wave{0%,to{transform:rotate(0)}25%{transform:rotate(-52deg)}50%{transform:rotate(-18deg)}75%{transform:rotate(-48deg)}}@keyframes orbit-shrug-left{0%,to{transform:rotate(0)}45%{transform:rotate(38deg)}}@keyframes orbit-shrug-right{0%,to{transform:rotate(0)}45%{transform:rotate(-38deg)}}@keyframes orbit-cheer{0%,to{transform:translateY(0) scale(1)}35%{transform:translateY(-24px) scale(1.04)}65%{transform:translateY(0) scale(.98)}82%{transform:translateY(-8px)}}@keyframes orbit-concern{0%,to{transform:rotate(0)}30%{transform:rotate(-5deg) translateY(2px)}65%{transform:rotate(3deg)}}@keyframes tail-flick{0%,to{transform:rotate(0)}50%{transform:rotate(5deg)}}@keyframes mira-bob{0%,to{transform:translateY(0) rotate(-.5deg)}50%{transform:translateY(-10px) rotate(.5deg)}}@keyframes page-flutter{0%,to{transform:translateY(0) rotate(-3deg)}50%{transform:translateY(-9px) rotate(4deg)}}@keyframes mira-nod{0%,to{transform:translateY(0) rotate(0)}35%{transform:translateY(11px) rotate(2deg)}70%{transform:translateY(-3px) rotate(-1deg)}}@keyframes mira-wave{0%,to{transform:rotate(0)}25%{transform:rotate(-58deg)}50%{transform:rotate(-20deg)}75%{transform:rotate(-52deg)}}@keyframes mira-shrug-left{0%,to{transform:rotate(0)}45%{transform:rotate(26deg)}}@keyframes mira-shrug-right{0%,to{transform:rotate(0)}45%{transform:rotate(-26deg)}}@keyframes mira-cheer{0%,to{transform:translateY(0)}35%{transform:translateY(-22px)}65%{transform:translateY(0)}82%{transform:translateY(-8px)}}@keyframes mira-concern{0%,to{transform:translateY(0) rotate(0)}35%{transform:translateY(4px) rotate(-6deg)}70%{transform:translateY(0) rotate(3deg)}}@keyframes sparkle-pop{0%{transform:scale(.8) rotate(-6deg);opacity:.45}to{transform:scale(1.12) rotate(6deg);opacity:1}}.presence-face[data-calm=true] *,.presence-face[data-calm=true] *:before,.presence-face[data-calm=true] *:after{animation:none!important;transition:none!important}.presence-face[data-calm=true][data-state=thinking] .figure-inner,.presence-face[data-calm=true][data-state=working] .figure-inner,.presence-face[data-calm=true][data-state=speaking] .figure-inner{transform:none}.presence-face[data-stale=true] .orbit-rotor,.presence-face[data-stale=true] .orbit-ring,.presence-face[data-stale=true] .figure-inner,.presence-face[data-stale=true] .mira-page,.presence-face[data-stale=true] .prop,.presence-face[data-stale=true] .antenna-orb,.presence-face[data-stale=true] .mira-tail,.presence-face[data-stale=true] .sparkle{animation-play-state:paused!important}@media(prefers-reduced-motion:reduce){.presence-face *,.presence-face *:before,.presence-face *:after{animation:none!important;transition:none!important}}', _ = ":host{all:initial;color:#f4f1e8;font-family:Segoe UI Variable Text,Segoe UI,system-ui,-apple-system,BlinkMacSystemFont,sans-serif;font-size:14px;line-height:1.45;display:inline-block;color-scheme:dark}*,*:before,*:after{box-sizing:border-box}[hidden]{display:none!important}.ap-widget{--ap-bg: rgba(14, 18, 28, .94);--ap-surface: rgba(255, 255, 255, .045);--ap-line: rgba(255, 255, 255, .09);--ap-line-strong: rgba(255, 255, 255, .17);--ap-ink: #f4f1e8;--ap-soft: #d6d3ca;--ap-muted: #8e97a8;--ap-dim: #667083;--ap-lime: #c9f56b;--ap-mint: #5ee6b0;--ap-amber: #ffc24b;--ap-red: #ff7a7a;--ap-sky: #7cc7ff;position:relative;display:inline-block;text-align:left;color:var(--ap-ink);font-family:Segoe UI Variable Text,Segoe UI,system-ui,-apple-system,BlinkMacSystemFont,sans-serif}.ap-face{width:100%;aspect-ratio:1 / 1;flex:none;border-radius:15px;background:radial-gradient(circle at 50% 45%,#c9f56b21,#ffffff06 70%)}.ap-corner{display:inline-flex;align-items:center;gap:10px;padding:6px 16px 6px 6px;border:1px solid var(--ap-line-strong);border-radius:20px;background:var(--ap-bg);color:var(--ap-ink);font:inherit;cursor:pointer;backdrop-filter:blur(16px);box-shadow:0 24px 60px #0000008c,inset 0 1px #ffffff0f;transition:transform .16s ease,border-color .16s ease}.ap-corner:hover{transform:translateY(-2px);border-color:#c9f56b5c}.ap-corner:focus-visible{outline:2px solid var(--ap-lime);outline-offset:3px}.ap-corner .ap-face{width:62px;height:62px}.ap-corner-text{display:grid;gap:2px;min-width:0}.ap-corner-kicker{font-family:Cascadia Code,SFMono-Regular,Consolas,monospace;font-size:9px;font-weight:700;letter-spacing:.15em;text-transform:uppercase;color:var(--ap-dim)}.ap-corner-state{font-weight:650;font-size:13.5px;color:var(--ap-ink);max-width:190px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.ap-dot{width:8px;height:8px;border-radius:50%;background:var(--ap-dim);flex:none;margin-right:3px}.ap-dot[data-mode=live]{background:var(--ap-mint);box-shadow:0 0 0 4px #5ee6b029}.ap-dot[data-mode=warn]{background:var(--ap-amber);box-shadow:0 0 0 4px #ffc24b29}.ap-dot[data-mode=closed]{background:#8e97a8}.ap-dot[data-mode=archived],.ap-dot[data-mode=muted]{background:var(--ap-dim)}.ap-panel{position:absolute;right:0;bottom:calc(100% + 12px);width:min(344px,calc(100vw - 32px));padding:17px;border-radius:20px;background:var(--ap-bg);border:1px solid var(--ap-line-strong);color:var(--ap-ink);backdrop-filter:blur(20px);box-shadow:0 30px 90px #000000a6;z-index:10}.ap-panel-head{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;margin-bottom:8px}.ap-panel-head h2,.ap-state{margin:0;font-family:Bahnschrift,DIN Alternate,Segoe UI Variable Display,Segoe UI,system-ui,sans-serif;font-size:19px;line-height:1.18;font-weight:650;letter-spacing:.005em;color:var(--ap-ink)}.ap-state[data-state=thinking]{color:#b7a6ff}.ap-state[data-state=working]{color:var(--ap-mint)}.ap-state[data-state=waiting_for_approval]{color:var(--ap-amber)}.ap-state[data-state=waiting_for_input]{color:var(--ap-sky)}.ap-state[data-state=done]{color:var(--ap-mint)}.ap-state[data-state=failed]{color:var(--ap-red)}.ap-state[data-state=cancelled]{color:#c2c9d6}.ap-close{border:1px solid var(--ap-line);background:#ffffff0a;color:var(--ap-muted);width:28px;height:28px;border-radius:9px;font-size:17px;line-height:1;cursor:pointer;flex:none}.ap-close:hover{color:var(--ap-ink);border-color:var(--ap-line-strong)}.ap-close:focus-visible{outline:2px solid var(--ap-lime);outline-offset:2px}.ap-speech{margin:10px 0 0;padding:11px 13px;border-radius:12px;background:#c9f56b13;border:1px solid rgba(201,245,107,.2);color:var(--ap-ink);font-size:13.5px;overflow-wrap:anywhere;white-space:pre-wrap;unicode-bidi:isolate}.ap-speech.is-default{background:#ffffff08;border-color:var(--ap-line);color:var(--ap-muted);font-style:italic}.ap-detail{margin:10px 0 0;color:var(--ap-muted);font-size:12.5px;overflow-wrap:anywhere;white-space:pre-wrap;unicode-bidi:isolate}.ap-meta{display:flex;align-items:center;flex-wrap:wrap;gap:8px;margin-top:12px}.ap-freshness{margin:0;font-family:Cascadia Code,SFMono-Regular,Consolas,monospace;font-size:10px;font-weight:600;color:var(--ap-muted)}.ap-freshness[data-mode=warn]{color:var(--ap-amber)}.ap-freshness[data-mode=live]{color:var(--ap-mint)}.ap-badge{display:inline-flex;align-items:center;gap:6px;padding:3px 8px;border-radius:999px;background:#ffffff0e;border:1px solid var(--ap-line);color:var(--ap-soft);font-family:Cascadia Code,SFMono-Regular,Consolas,monospace;font-size:9.5px;font-weight:600;letter-spacing:.01em}.ap-chips{list-style:none;margin:12px 0 0;padding:0;display:grid;gap:6px}.ap-chip{display:flex;align-items:center;gap:8px;padding:7px 9px;border-radius:10px;background:var(--ap-surface);border:1px solid var(--ap-line);font-size:11.5px}.ap-chip-kind{font-family:Cascadia Code,SFMono-Regular,Consolas,monospace;text-transform:uppercase;letter-spacing:.08em;font-size:8.5px;font-weight:700;color:var(--ap-dim)}.ap-chip-label{flex:1;min-width:0;font-weight:600;color:var(--ap-soft);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;overflow-wrap:anywhere}.ap-chip-status{font-family:Cascadia Code,SFMono-Regular,Consolas,monospace;font-size:9px;font-weight:700;color:var(--ap-muted)}.ap-chip[data-status=done] .ap-chip-status{color:var(--ap-mint)}.ap-chip[data-status=failed] .ap-chip-status{color:var(--ap-red)}.ap-chip[data-status=waiting] .ap-chip-status{color:var(--ap-amber)}.ap-chip[data-status=running] .ap-chip-status{color:var(--ap-sky)}.ap-chip[data-status=pending] .ap-chip-status{color:#b7a6ff}.ap-chip[data-status=skipped] .ap-chip-status{color:#aeb6c4}.ap-note{margin:12px 0 0;padding-top:10px;border-top:1px solid var(--ap-line);font-size:10.5px;line-height:1.5;color:var(--ap-dim)}.ap-stage{display:grid;grid-template-columns:minmax(150px,236px) minmax(0,1fr);gap:20px;align-items:center;width:100%;max-width:660px;padding:22px;border-radius:22px;border:1px solid var(--ap-line);color:var(--ap-ink);background:radial-gradient(360px 240px at 26% 40%,rgba(201,245,107,.1),transparent 68%),linear-gradient(180deg,#111520,#0a0d15);box-shadow:0 26px 70px #00000075,inset 0 1px #ffffff0f}.ap-stage-figure{width:100%;max-width:236px;justify-self:center}.ap-stage-body{min-width:0}.ap-stage .ap-state{font-size:24px}.ap-stage .ap-note{color:var(--ap-dim)}.ap-inline{width:100%;max-width:360px;padding:16px;border-radius:18px;border:1px solid var(--ap-line);background:linear-gradient(180deg,#161b29f5,#0d111bf5);color:var(--ap-ink);box-shadow:0 22px 56px #0000006b}.ap-inline .ap-face{max-width:170px;margin:0 auto 8px}.ap-inline .ap-state{margin-bottom:2px}@media(max-width:520px){.ap-stage{grid-template-columns:1fr}.ap-stage-figure{max-width:180px}}@media(prefers-reduced-motion:reduce){.ap-corner{transition:none}}", E = `
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 360 360" role="img" aria-hidden="true" focusable="false">
  <circle class="orbit-ring" cx="180" cy="186" r="142" fill="none" stroke="currentColor" stroke-width="1.6" stroke-dasharray="2 12" stroke-linecap="round" opacity="0.65"/>
  <g class="orbit-rotor">
    <circle cx="180" cy="44" r="6.5" class="accent-fill"/>
    <circle cx="308" cy="238" r="3.5" fill="currentColor" opacity="0.6"/>
  </g>
  <ellipse class="ground-shadow" cx="180" cy="328" rx="98" ry="13" fill="#000000" opacity="0.42"/>
  <g class="figure-art">
    <line x1="180" y1="98" x2="180" y2="58" stroke="#6E7689" stroke-width="7" stroke-linecap="round"/>
    <circle class="accent-fill antenna-orb" cx="180" cy="46" r="12"/>
    <circle cx="176" cy="42" r="3.5" fill="#FFFFFF" opacity="0.8"/>

    <path class="arm arm-left" d="M74 222 C 42 226 30 252 42 276" fill="none" stroke="#272C3B" stroke-width="17" stroke-linecap="round"/>
    <circle class="hand hand-left" cx="44" cy="279" r="11.5" fill="#272C3B"/>
    <path class="arm arm-right" d="M286 222 C 318 226 330 252 318 276" fill="none" stroke="#272C3B" stroke-width="17" stroke-linecap="round"/>
    <circle class="hand hand-right" cx="316" cy="279" r="11.5" fill="#272C3B"/>

    <path d="M180 84 C 252 84 298 132 298 198 C 298 268 250 312 180 312 C 110 312 62 268 62 198 C 62 132 108 84 180 84 Z" fill="#EEE8DA"/>
    <path d="M94 246 C 112 290 150 308 180 308 C 218 308 254 290 270 254 C 246 282 214 294 180 294 C 144 294 112 280 94 246 Z" fill="#B9B09C" opacity="0.45"/>
    <path d="M96 168 C 106 132 136 110 172 106" fill="none" stroke="#FFFFFF" stroke-width="10" stroke-linecap="round" opacity="0.7"/>

    <rect x="96" y="128" width="168" height="118" rx="52" fill="#0B0E15"/>
    <rect x="96" y="128" width="168" height="118" rx="52" fill="none" stroke="#3A4256" stroke-width="3"/>
    <rect x="104" y="136" width="152" height="102" rx="44" fill="none" stroke="currentColor" stroke-width="2" opacity="0.28"/>

    <g class="eyes eyes-normal">
      <circle class="accent-fill" cx="146" cy="184" r="12.5"/>
      <circle class="accent-fill" cx="214" cy="184" r="12.5"/>
      <circle cx="150" cy="179" r="4" fill="#FFFFFF" opacity="0.92"/>
      <circle cx="218" cy="179" r="4" fill="#FFFFFF" opacity="0.92"/>
    </g>
    <g class="eyes eyes-happy">
      <path class="accent-stroke" d="M130 188 Q146 168 162 188" fill="none" stroke-width="8.5" stroke-linecap="round"/>
      <path class="accent-stroke" d="M198 188 Q214 168 230 188" fill="none" stroke-width="8.5" stroke-linecap="round"/>
    </g>
    <g class="eyes eyes-focus">
      <ellipse class="accent-fill" cx="146" cy="182" rx="10.5" ry="6.5"/>
      <ellipse class="accent-fill" cx="214" cy="182" rx="10.5" ry="6.5"/>
      <circle cx="149" cy="180" r="2.4" fill="#FFFFFF" opacity="0.85"/>
      <circle cx="217" cy="180" r="2.4" fill="#FFFFFF" opacity="0.85"/>
      <path class="accent-stroke" d="M128 166 L160 171" stroke-width="4.5" stroke-linecap="round"/>
      <path class="accent-stroke" d="M232 166 L200 171" stroke-width="4.5" stroke-linecap="round"/>
    </g>
    <g class="eyes eyes-worried">
      <circle class="accent-fill" cx="146" cy="186" r="11.5"/>
      <circle class="accent-fill" cx="214" cy="186" r="11.5"/>
      <circle cx="150" cy="182" r="3.6" fill="#FFFFFF" opacity="0.9"/>
      <circle cx="218" cy="182" r="3.6" fill="#FFFFFF" opacity="0.9"/>
      <path class="accent-stroke" d="M128 164 L160 171" stroke-width="4.5" stroke-linecap="round"/>
      <path class="accent-stroke" d="M232 164 L200 171" stroke-width="4.5" stroke-linecap="round"/>
    </g>

    <ellipse class="cheek" cx="124" cy="214" rx="11" ry="5.5" fill="#FF8A65" opacity="0.6"/>
    <ellipse class="cheek" cx="236" cy="214" rx="11" ry="5.5" fill="#FF8A65" opacity="0.6"/>

    <path class="mouth mouth-smile accent-stroke" d="M166 214 Q180 228 194 214" fill="none" stroke-width="5.5" stroke-linecap="round"/>
    <line class="mouth mouth-flat accent-stroke" x1="168" y1="219" x2="192" y2="219" stroke-width="5.5" stroke-linecap="round"/>
    <ellipse class="mouth mouth-talk accent-fill" cx="180" cy="218" rx="11.5" ry="8.5"/>
  </g>

  <g class="prop prop-think">
    <circle cx="296" cy="104" r="5" fill="currentColor"/><circle cx="314" cy="88" r="7" fill="currentColor"/><circle cx="338" cy="68" r="9" fill="currentColor"/>
  </g>
  <g class="prop prop-work">
    <circle cx="310" cy="90" r="27" fill="#0D1119" stroke="#5EE6B0" stroke-width="4"/>
    <path d="M298 90 H322 M310 78 V102" stroke="#5EE6B0" stroke-width="6" stroke-linecap="round"/>
  </g>
  <g class="prop prop-approval">
    <rect x="276" y="58" width="70" height="70" rx="22" fill="#2B2110" stroke="#FFC24B" stroke-width="4"/>
    <path d="M311 76 V96" stroke="#FFC24B" stroke-width="8" stroke-linecap="round"/>
    <circle cx="311" cy="110" r="4.5" fill="#FFC24B"/>
  </g>
  <g class="prop prop-input">
    <circle cx="312" cy="92" r="34" fill="#0E2233" stroke="#7CC7FF" stroke-width="4"/>
    <path d="M299 82 Q301 68 314 69 Q329 70 327 84 Q325 93 315 96 V101" fill="none" stroke="#7CC7FF" stroke-width="7" stroke-linecap="round"/>
    <circle cx="315" cy="112" r="4.2" fill="#7CC7FF"/>
  </g>
  <g class="prop prop-done">
    <circle cx="312" cy="92" r="32" fill="#0D261F" stroke="#5EE6B0" stroke-width="4"/>
    <path d="M296 92 L308 104 L330 80" fill="none" stroke="#5EE6B0" stroke-width="8" stroke-linecap="round" stroke-linejoin="round"/>
  </g>
  <g class="prop prop-failed">
    <circle cx="312" cy="92" r="32" fill="#2B1414" stroke="#FF7A7A" stroke-width="4"/>
    <path d="M312 75 V96" stroke="#FF7A7A" stroke-width="8" stroke-linecap="round"/>
    <circle cx="312" cy="109" r="4.5" fill="#FF7A7A"/>
  </g>
  <g class="prop prop-cancel">
    <circle cx="312" cy="92" r="32" fill="#1B1F2A" stroke="#8E97A8" stroke-width="4"/>
    <path d="M298 92 H326" stroke="#8E97A8" stroke-width="8" stroke-linecap="round"/>
  </g>
  <path class="sparkle sparkle-one" d="M310 54 l5 12 12 5 -12 5 -5 12 -5 -12 -12 -5 12 -5 z" fill="#FFC24B"/>
  <path class="sparkle sparkle-two" d="M338 132 l3 7 7 3 -7 3 -3 7 -3 -7 -7 -3 7 -3 z" fill="#5EE6B0" opacity="0.8"/>
</svg>
`, A = `
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" role="img" aria-hidden="true" focusable="false">
  <ellipse class="ground-shadow" cx="258" cy="468" rx="142" ry="17" fill="#111827" opacity="0.10"/>

  <g class="figure-art">
    <g class="mira-tail">
      <path d="M 294 390 C 350 405 402 440 434 478 C 419 491 395 485 373 468 C 344 446 318 418 286 405 Z" fill="#111827"/>
      <path d="M 386 454 C 407 472 423 483 434 478 C 426 489 409 486 394 473 Z" fill="#F4F5F9" opacity="0.92"/>
      <path d="M 360 432 C 381 448 397 459 409 465 C 400 472 384 466 371 453 Z" fill="#6D28D9" opacity="0.30"/>
    </g>

    <g stroke="#4B5563" stroke-width="9" stroke-linecap="round" fill="none">
      <path d="M 211 431 L 206 457 M 206 457 L 190 466 M 206 457 L 207 470 M 206 457 L 222 466"/>
      <path d="M 301 431 L 306 457 M 306 457 L 290 466 M 306 457 L 307 470 M 306 457 L 322 466"/>
    </g>

    <ellipse cx="256" cy="327" rx="126" ry="132" fill="#111827"/>
    <ellipse cx="256" cy="349" rx="88" ry="99" fill="#F4F5F9"/>

    <path class="wing wing-left" d="M 143 280 C 116 320 122 390 164 423 C 185 439 205 428 204 399 C 203 358 186 306 169 280 Z" fill="#1F2937"/>
    <path class="wing wing-right" d="M 365 277 C 391 310 397 369 369 403 C 351 424 331 414 331 390 C 331 349 346 304 355 281 Z" fill="#1F2937"/>
    <path d="M 159 318 C 149 346 151 374 162 395" stroke="#F4F5F9" stroke-width="9" stroke-linecap="round" opacity="0.9" fill="none"/>
    <path d="M 161 322 C 151 351 154 384 168 405" stroke="#F4F5F9" stroke-width="5" stroke-linecap="round" opacity="0.35" fill="none"/>

    <path d="M 167 252 C 201 270 311 270 345 252 L 337 289 C 302 307 210 307 175 289 Z" fill="#6D28D9"/>
    <path class="scarf-tail" d="M 332 277 C 361 291 373 326 355 344 C 343 356 328 343 333 328 C 338 313 328 300 318 292 Z" fill="#4C1D95"/>

    <g class="mira-head">
      <circle cx="256" cy="184" r="109" fill="#111827"/>
      <path d="M 241 80 C 231 52 209 42 191 46 C 214 51 223 64 225 84 Z" fill="#111827"/>
      <path d="M 257 78 C 260 47 277 34 296 37 C 275 45 269 59 266 80 Z" fill="#111827"/>
      <path d="M 152 196 Q 196 214 248 206 Q 296 214 360 196" fill="none" stroke="#6D28D9" stroke-width="0"/>

      <g class="eyes eyes-normal">
        <circle cx="216" cy="177" r="28" fill="#FFFFFF"/>
        <circle cx="296" cy="177" r="28" fill="#FFFFFF"/>
        <circle class="pupil" cx="222" cy="181" r="13.5" fill="#111827"/>
        <circle class="pupil" cx="302" cy="181" r="13.5" fill="#111827"/>
        <circle class="pupil" cx="227" cy="175" r="5" fill="#FFFFFF"/>
        <circle class="pupil" cx="307" cy="175" r="5" fill="#FFFFFF"/>
      </g>
      <g class="eyes eyes-happy">
        <path d="M 194 184 Q 216 158 238 184" fill="none" stroke="#F4F5F9" stroke-width="12" stroke-linecap="round"/>
        <path d="M 274 184 Q 296 158 318 184" fill="none" stroke="#F4F5F9" stroke-width="12" stroke-linecap="round"/>
      </g>
      <g class="eyes eyes-focus">
        <ellipse cx="216" cy="180" rx="24" ry="16" fill="#FFFFFF"/>
        <ellipse cx="296" cy="180" rx="24" ry="16" fill="#FFFFFF"/>
        <circle cx="221" cy="182" r="11" fill="#111827"/>
        <circle cx="301" cy="182" r="11" fill="#111827"/>
        <circle cx="225" cy="178" r="4" fill="#FFFFFF"/>
        <circle cx="305" cy="178" r="4" fill="#FFFFFF"/>
        <path d="M 186 156 L 240 164" stroke="#F4F5F9" stroke-width="7" stroke-linecap="round"/>
        <path d="M 326 156 L 272 164" stroke="#F4F5F9" stroke-width="7" stroke-linecap="round"/>
      </g>
      <g class="eyes eyes-worried">
        <circle cx="216" cy="180" r="27" fill="#FFFFFF"/>
        <circle cx="296" cy="180" r="27" fill="#FFFFFF"/>
        <circle cx="222" cy="185" r="12.5" fill="#111827"/>
        <circle cx="302" cy="185" r="12.5" fill="#111827"/>
        <circle cx="227" cy="180" r="4.5" fill="#FFFFFF"/>
        <circle cx="307" cy="180" r="4.5" fill="#FFFFFF"/>
        <path d="M 186 146 L 242 156" stroke="#F4F5F9" stroke-width="7" stroke-linecap="round"/>
        <path d="M 326 146 L 270 156" stroke="#F4F5F9" stroke-width="7" stroke-linecap="round"/>
      </g>

      <ellipse class="cheek" cx="186" cy="219" rx="18" ry="9" fill="#A78BFA" opacity="0.32"/>
      <ellipse class="cheek" cx="326" cy="219" rx="18" ry="9" fill="#A78BFA" opacity="0.32"/>

      <g class="beak beak-closed">
        <path d="M 238 205 Q 256 194 274 205 L 263 231 Q 256 241 249 231 Z" fill="#D97706"/>
        <path d="M 247 210 Q 256 206 265 210" stroke="#FBBF24" stroke-width="3" stroke-linecap="round" fill="none"/>
      </g>
      <g class="beak beak-open">
        <path d="M 236 202 Q 256 190 276 202 L 268 214 Q 256 220 244 214 Z" fill="#D97706"/>
        <ellipse cx="256" cy="220" rx="13" ry="12" fill="#7C2D12"/>
        <path d="M 246 232 Q 256 242 266 232 Q 256 227 246 232 Z" fill="#F59E0B"/>
      </g>
    </g>

    <path d="M 331 278 C 353 302 362 345 351 389" stroke="#4C1D95" stroke-width="9" stroke-linecap="round" fill="none"/>
    <g class="mira-page">
      <g transform="translate(338 292) rotate(8)">
        <rect x="0" y="0" width="88" height="108" rx="11" fill="#FFFFFF" stroke="#DDD6FE" stroke-width="3"/>
        <path d="M 14 26 H 74 M 14 43 H 61 M 14 60 H 69" stroke="#9CA3AF" stroke-width="5" stroke-linecap="round"/>
        <path d="M 47 79 L 57 89 L 76 67" stroke="#6D28D9" stroke-width="7" fill="none" stroke-linecap="round" stroke-linejoin="round"/>
      </g>
    </g>
  </g>

  <g class="prop prop-think">
    <circle cx="412" cy="128" r="6" fill="#6D28D9"/><circle cx="438" cy="104" r="9" fill="#6D28D9"/><circle cx="470" cy="74" r="12" fill="#6D28D9"/>
  </g>
  <g class="prop prop-work">
    <circle cx="430" cy="104" r="34" fill="#FFFFFF" stroke="#6D28D9" stroke-width="5"/>
    <path d="M416 104 H444 M430 90 V118" stroke="#6D28D9" stroke-width="7" stroke-linecap="round"/>
  </g>
  <g class="prop prop-approval">
    <rect x="392" y="62" width="82" height="82" rx="25" fill="#FEF3C7" stroke="#D97706" stroke-width="6"/>
    <path d="M433 83 V106" stroke="#B45309" stroke-width="9" stroke-linecap="round"/>
    <circle cx="433" cy="122" r="6" fill="#B45309"/>
  </g>
  <g class="prop prop-input">
    <circle cx="434" cy="104" r="40" fill="#E0F2FE" stroke="#0369A1" stroke-width="6"/>
    <path d="M419 93 Q421 77 435 78 Q452 79 450 94 Q448 104 437 108 V113" fill="none" stroke="#075985" stroke-width="8" stroke-linecap="round"/>
    <circle cx="437" cy="126" r="5" fill="#075985"/>
  </g>
  <g class="prop prop-done">
    <circle cx="434" cy="104" r="38" fill="#D1FAE5" stroke="#047857" stroke-width="6"/>
    <path d="M415 104 L429 118 L454 90" fill="none" stroke="#047857" stroke-width="9" stroke-linecap="round" stroke-linejoin="round"/>
  </g>
  <g class="prop prop-failed">
    <circle cx="434" cy="104" r="38" fill="#FEE2E2" stroke="#B42318" stroke-width="6"/>
    <path d="M434 84 V107" stroke="#B42318" stroke-width="9" stroke-linecap="round"/>
    <circle cx="434" cy="123" r="6" fill="#B42318"/>
  </g>
  <g class="prop prop-cancel">
    <circle cx="434" cy="104" r="38" fill="#E2E8F0" stroke="#475569" stroke-width="6"/>
    <path d="M418 104 H450" stroke="#475569" stroke-width="9" stroke-linecap="round"/>
  </g>
  <g class="mira-sparkles">
    <path class="sparkle sparkle-one" d="M 412 150 l 6 15 15 6 -15 6 -6 15 -6 -15 -15 -6 15 -6 z" fill="#6D28D9" opacity="0.75"/>
    <path class="sparkle sparkle-two" d="M 462 146 l 4 9 9 4 -9 4 -4 9 -4 -9 -9 -4 9 -4 z" fill="#D97706" opacity="0.8"/>
  </g>
</svg>
`, D = ["orbit", "mira"];
function B(t) {
  return t === "mira" ? A : E;
}
const P = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120" role="img" aria-hidden="true"><circle cx="60" cy="60" r="48" fill="#6D28D9"/><circle cx="45" cy="55" r="7" fill="#fff"/><circle cx="75" cy="55" r="7" fill="#fff"/></svg>';
function L(t) {
  try {
    const e = new DOMParser().parseFromString(t, "image/svg+xml"), a = e.documentElement;
    if (!a || a.nodeName.toLowerCase() !== "svg" || e.getElementsByTagName("parsererror").length > 0)
      throw new Error("bad svg");
    return document.importNode(a, !0);
  } catch {
    const e = new DOMParser().parseFromString(P, "image/svg+xml");
    return document.importNode(e.documentElement, !0);
  }
}
function Y(t) {
  return t === "mira" || t === "orbit" ? t : "orbit";
}
function R(t) {
  return D.includes(t);
}
class T {
  root;
  figure;
  skin;
  calm;
  reactionTimer = null;
  lastReactionSeq = -1 / 0;
  activeReaction = null;
  constructor(e = "orbit", a = {}) {
    this.skin = e, this.calm = !!a.calm, this.root = document.createElement("div"), this.root.className = "presence-face", this.root.dataset.skin = e, this.root.dataset.state = "idle", this.root.dataset.mouth = "0", this.root.dataset.calm = String(this.calm), this.root.dataset.stale = "false", this.figure = document.createElement("div"), this.figure.className = "figure-inner", this.root.append(this.figure), this.mountSvg();
  }
  mountSvg() {
    this.figure.replaceChildren(L(B(this.skin)));
  }
  setSkin(e) {
    this.skin = e, this.root.dataset.skin = e, this.mountSvg();
  }
  setCalm(e) {
    this.calm = e, this.root.dataset.calm = String(e), e && this.clearReaction();
  }
  setStale(e) {
    this.root.dataset.stale = String(e);
  }
  setMouth(e) {
    this.root.dataset.mouth = String(Math.max(0, Math.min(3, Math.round(e))));
  }
  setState(e) {
    this.root.dataset.state = e;
  }
  update(e, a = {}) {
    this.root.dataset.state = e.state;
    const o = !!a.calm || this.calm;
    e.reaction && (a.animateReaction && !o && e.reaction.seq !== this.lastReactionSeq && this.playReaction(e.reaction.name), this.lastReactionSeq = e.reaction.seq);
  }
  playReaction(e) {
    this.calm || (this.clearReaction(), this.activeReaction = e, this.figure.offsetWidth, this.figure.classList.add(`reaction-${e}`), this.reactionTimer = window.setTimeout(() => {
      this.clearReaction();
    }, 1050));
  }
  clearReaction() {
    this.reactionTimer !== null && (window.clearTimeout(this.reactionTimer), this.reactionTimer = null), this.activeReaction && (this.figure.classList.remove(`reaction-${this.activeReaction}`), this.activeReaction = null);
    for (const e of C)
      this.figure.classList.remove(`reaction-${e}`);
  }
  destroy() {
    this.clearReaction(), this.root.remove();
  }
}
const q = /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/, I = /* @__PURE__ */ new Set(["corner", "stage", "inline"]), x = {
  idle: "Ready when the run starts.",
  thinking: "The agent is thinking.",
  working: "A tool or step is running.",
  waiting_for_approval: "The agent is waiting for a decision.",
  waiting_for_input: "The agent needs an answer.",
  speaking: "The agent is answering.",
  done: "The run finished.",
  failed: "The run ended with an error.",
  cancelled: "The run stopped before finishing."
};
function H(t) {
  return t.startsWith("fixture-") ? "fixture" : t.startsWith("openjiuwen-scripted-auto-") ? "openjiuwen-scripted-auto" : t.startsWith("openjiuwen-scripted-") ? "openjiuwen-scripted" : t.startsWith("openjiuwen-live-") ? "openjiuwen-live" : t.startsWith("swarm-") ? "jiuwenswarm" : "local";
}
function i(t, e = "", a) {
  const o = document.createElement(t);
  return e && (o.className = e), a !== void 0 && (o.textContent = a), o;
}
function N() {
  try {
    const t = new URL(import.meta.url);
    return t.protocol !== "http:" && t.protocol !== "https:" ? null : t.origin;
  } catch {
    return null;
  }
}
class z extends HTMLElement {
  static get observedAttributes() {
    return ["run-id", "mode", "skin", "calm"];
  }
  shadow;
  built = !1;
  root;
  face;
  cornerButton;
  cornerFaceMount;
  cornerState;
  cornerDot;
  cornerPanel;
  cornerPanelState;
  cornerPanelSpeech;
  cornerPanelDetail;
  cornerPanelFreshness;
  cornerPanelProvenance;
  cornerPanelChips;
  fullPanel;
  fullFigureMount;
  fullState;
  fullSpeech;
  fullDetail;
  fullFreshness;
  fullProvenance;
  fullChips;
  closeButton;
  runId = "";
  mode = "corner";
  skin = "orbit";
  calm = !1;
  open = !1;
  snapshot = u();
  baselineSeq = -1;
  connection = "connecting";
  closed = !1;
  lastMessageAt = Date.now();
  emptyMessage = "No run selected. Add a run-id attribute to connect.";
  source = null;
  tickTimer = null;
  keydownHandler = (e) => {
    e.key === "Escape" && this.open && (this.setOpen(!1), this.cornerButton.focus());
  };
  constructor() {
    super(), this.shadow = this.attachShadow({ mode: "open" });
    try {
      if (typeof CSSStyleSheet < "u" && "adoptedStyleSheets" in this.shadow) {
        const e = new CSSStyleSheet();
        e.replaceSync(`${_}
${M}`), this.shadow.adoptedStyleSheets = [e];
      }
    } catch {
    }
  }
  connectedCallback() {
    this.built || (this.build(), this.built = !0), this.readAttributes(), this.addEventListener("keydown", this.keydownHandler), this.applySkinAndCalm(), this.applyMode(), this.reconnect(), this.tickTimer === null && (this.tickTimer = window.setInterval(() => {
      this.isConnected && this.render();
    }, 1e3));
  }
  disconnectedCallback() {
    this.disconnect(), this.removeEventListener("keydown", this.keydownHandler), this.tickTimer !== null && (window.clearInterval(this.tickTimer), this.tickTimer = null);
  }
  attributeChangedCallback(e, a, o) {
    if (a === o || !this.built) return;
    const s = this.runId, n = this.mode, r = this.skin, c = this.calm;
    this.readAttributes(), e === "skin" && this.skin !== r ? (this.applySkinAndCalm(), this.render()) : e === "calm" && this.calm !== c ? (this.applySkinAndCalm(), this.render()) : e === "mode" && this.mode !== n ? (this.applyMode(), this.render()) : e === "run-id" && this.runId !== s && this.reconnect();
  }
  readAttributes() {
    const e = this.getAttribute("run-id") ?? "";
    this.runId = e.trim(), this.mode = I.has(this.getAttribute("mode") ?? "") ? this.getAttribute("mode") : "corner", this.skin = this.attributeSkin();
    const a = this.getAttribute("calm");
    this.calm = a !== null && a.toLowerCase() !== "false";
  }
  attributeSkin() {
    const e = this.getAttribute("skin");
    return R(e ?? "") ? e : Y(e);
  }
  build() {
    this.root = i("div", "ap-widget"), this.face = new T(this.skin, { calm: this.calm }), this.cornerButton = i("button", "ap-corner"), this.cornerButton.type = "button", this.cornerButton.setAttribute("aria-expanded", "false"), this.cornerButton.setAttribute("aria-controls", "ap-panel"), this.cornerFaceMount = i("span", "ap-face");
    const e = i("span", "ap-corner-text"), a = i("span", "ap-corner-kicker", "Avatar");
    this.cornerState = i("span", "ap-corner-state", "Idle"), e.append(a, this.cornerState), this.cornerDot = i("span", "ap-dot"), this.cornerDot.setAttribute("aria-hidden", "true"), this.cornerButton.append(this.cornerFaceMount, e, this.cornerDot), this.cornerButton.addEventListener("click", () => this.setOpen(!this.open)), this.cornerPanel = i("div", "ap-panel"), this.cornerPanel.id = "ap-panel", this.cornerPanel.hidden = !0;
    const o = i("div", "ap-panel-head");
    this.cornerPanelState = i("h2", "ap-state", "Idle"), this.closeButton = i("button", "ap-close", "×"), this.closeButton.type = "button", this.closeButton.setAttribute("aria-label", "Close presence details"), this.closeButton.addEventListener("click", () => {
      this.setOpen(!1), this.cornerButton.focus();
    }), o.append(this.cornerPanelState, this.closeButton), this.cornerPanelSpeech = i("p", "ap-speech"), this.cornerPanelDetail = i("p", "ap-detail"), this.cornerPanelFreshness = i("p", "ap-freshness"), this.cornerPanelProvenance = i("span", "ap-badge");
    const s = i("div", "ap-meta");
    s.append(this.cornerPanelFreshness, this.cornerPanelProvenance), this.cornerPanelChips = i("ul", "ap-chips");
    const n = i("p", "ap-note", "Read-only presence. Decisions stay in the agent's own interface.");
    this.cornerPanel.append(o, this.cornerPanelSpeech, this.cornerPanelDetail, s, this.cornerPanelChips, n), this.fullPanel = i("div", "ap-stage"), this.fullFigureMount = i("div", "ap-stage-figure");
    const r = i("div", "ap-stage-body");
    this.fullState = i("h2", "ap-state", "Idle"), this.fullSpeech = i("p", "ap-speech"), this.fullDetail = i("p", "ap-detail"), this.fullFreshness = i("p", "ap-freshness"), this.fullProvenance = i("span", "ap-badge");
    const c = i("div", "ap-meta");
    c.append(this.fullFreshness, this.fullProvenance), this.fullChips = i("ul", "ap-chips");
    const l = i("p", "ap-note", "Read-only presence. Decisions stay in the agent's own interface.");
    r.append(this.fullState, this.fullSpeech, this.fullDetail, c, this.fullChips, l), this.fullPanel.append(this.fullFigureMount, r), this.root.append(this.cornerButton, this.cornerPanel, this.fullPanel), this.shadow.append(this.root);
  }
  applySkinAndCalm() {
    this.face.setSkin(this.skin), this.face.setCalm(this.calm);
  }
  applyMode() {
    const e = this.mode === "corner";
    this.cornerButton.hidden = !e, this.cornerPanel.hidden = !e || !this.open, this.fullPanel.hidden = e, this.fullPanel.className = this.mode === "inline" ? "ap-inline" : "ap-stage", e ? this.cornerFaceMount.append(this.face.root) : this.fullFigureMount.append(this.face.root), this.cornerPanel.id = "ap-panel", this.cornerButton.setAttribute("aria-expanded", String(e && this.open));
  }
  setOpen(e) {
    this.open = e, this.mode === "corner" && (this.cornerPanel.hidden = !e, this.cornerButton.setAttribute("aria-expanded", String(e)));
  }
  disconnect() {
    this.source && (this.source.close(), this.source = null);
  }
  reconnect() {
    if (this.disconnect(), this.snapshot = u(), this.baselineSeq = -1, this.connection = "connecting", this.closed = !1, this.lastMessageAt = Date.now(), this.open = !1, this.setOpen(!1), !this.runId) {
      this.emptyMessage = "No run selected. Add a run-id attribute to connect.", this.connection = "closed", this.render();
      return;
    }
    if (!q.test(this.runId) || this.runId.includes("..")) {
      this.emptyMessage = "Invalid run id. Use letters, digits, dots, dashes, or underscores.", this.connection = "closed", this.render();
      return;
    }
    const e = N();
    if (!e) {
      this.emptyMessage = "The widget could not determine its Avatar server origin.", this.connection = "closed", this.render();
      return;
    }
    this.emptyMessage = "";
    const a = new EventSource(`${e}/api/runs/${encodeURIComponent(this.runId)}/events/stream`);
    this.source = a;
    const o = (n) => {
      if (this.source === a) {
        try {
          const r = JSON.parse(n.data);
          this.baselineSeq = Math.max(this.baselineSeq, r.last_seq), this.closed = r.closed, this.connection = r.closed ? "closed" : "live", this.lastMessageAt = Date.now();
        } catch {
        }
        this.render();
      }
    }, s = (n) => {
      if (this.source !== a) return;
      let r;
      try {
        r = JSON.parse(n.data);
      } catch {
        return;
      }
      let c = !1, l = !1;
      try {
        const p = this.snapshot.seq, d = v(this.snapshot, r);
        this.snapshot = d.snapshot, c = d.applied, l = c && r.seq > this.baselineSeq && p < r.seq && r.seq > this.baselineSeq;
      } catch {
        return;
      }
      c && (this.lastMessageAt = Date.now(), this.connection = "live", this.face.update(this.snapshot, { animateReaction: l && !!r.reaction, calm: this.calm }), this.render(), r.type === "bye" && (this.closed = !0, this.connection = "closed", a.close(), this.source === a && (this.source = null), this.render()));
    };
    a.addEventListener("hello", o), a.addEventListener("presence", s), a.addEventListener("bye", s), a.addEventListener("error", (n) => {
      if (this.source !== a) return;
      const r = n.data;
      if (typeof r == "string" && r.length > 0)
        try {
          if (JSON.parse(r).type === "error") {
            this.emptyMessage = "The server rejected this subscription.", this.render();
            return;
          }
        } catch {
        }
      this.connection = a.readyState === EventSource.CLOSED ? "closed" : "reconnecting", this.render();
    }), this.render();
  }
  freshness(e = Date.now()) {
    if (this.emptyMessage) return { text: "No live run", mode: "muted", stale: !1 };
    if (this.connection === "reconnecting") return { text: "Connection lost — reconnecting", mode: "warn", stale: !0 };
    if (this.connection === "connecting") return { text: "Connecting…", mode: "muted", stale: !1 };
    const a = Math.max(0, Math.floor((e - this.lastMessageAt) / 1e3));
    return this.closed ? { text: `Run complete · updated ${a}s ago`, mode: "closed", stale: !1 } : a >= 20 ? {
      text: `No update for ${a}s — last state: ${k[this.snapshot.state].toLowerCase()}`,
      mode: "warn",
      stale: !0
    } : { text: `Live · updated ${a}s ago`, mode: "live", stale: !1 };
  }
  render() {
    if (!this.built) return;
    const e = this.snapshot, a = !this.emptyMessage && !!this.runId, o = a ? e.state : "idle", s = a ? k[o] : "Idle", n = a && e.speech && e.speech.text.trim().length > 0 ? { text: e.speech.text, isDefault: !1 } : { text: a ? x[o] : this.emptyMessage || x.idle, isDefault: !0 }, r = a ? e.detail ?? "" : "", c = this.freshness(), l = a ? H(this.runId) : "local", p = a ? S[l] : "Not connected";
    this.face.setCalm(this.calm), this.face.setStale(a && c.stale), this.face.update(e, { animateReaction: !1, calm: this.calm }), this.cornerState.textContent = s, this.cornerDot.dataset.mode = a ? c.mode : "muted", this.cornerButton.setAttribute("aria-label", `${this.open ? "Close" : "Open"} presence details. State: ${s}.`), this.cornerButton.dataset.state = o, this.cornerPanelState.textContent = s, this.cornerPanelState.dataset.state = o, this.cornerPanelSpeech.textContent = n.text, this.cornerPanelSpeech.classList.toggle("is-default", n.isDefault), this.cornerPanelDetail.textContent = r, this.cornerPanelDetail.hidden = r === "", this.cornerPanelFreshness.textContent = c.text, this.cornerPanelFreshness.dataset.mode = c.mode, this.cornerPanelProvenance.textContent = p, this.updateChips(this.cornerPanelChips, e, a), this.fullState.textContent = s, this.fullState.dataset.state = o, this.fullSpeech.textContent = n.text, this.fullSpeech.classList.toggle("is-default", n.isDefault), this.fullDetail.textContent = r, this.fullDetail.hidden = r === "", this.fullFreshness.textContent = c.text, this.fullFreshness.dataset.mode = c.mode, this.fullProvenance.textContent = p, this.updateChips(this.fullChips, e, a);
  }
  updateChips(e, a, o) {
    for (; e.firstChild; ) e.removeChild(e.firstChild);
    const s = o ? a.chips.slice(0, 5) : [];
    e.hidden = s.length === 0;
    for (const n of s) {
      const r = i("li", "ap-chip");
      r.dataset.status = n.status, r.append(
        i("span", "ap-chip-kind", n.kind),
        i("span", "ap-chip-label", n.label),
        i("span", "ap-chip-status", n.status)
      ), e.append(r);
    }
  }
}
function Q(t = "avatar-presence") {
  typeof customElements > "u" || customElements.get(t) || customElements.define(t, z);
}
Q();
export {
  z as AvatarPresenceElement,
  Q as registerAvatarPresence
};
