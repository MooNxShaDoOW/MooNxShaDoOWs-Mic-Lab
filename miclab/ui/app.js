// MooNxShaDoOW's Mic Lab - the window. Talks to the app on this PC only.
"use strict";
const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
let S = null;          // last full state
let LANG = "en";

// ------------------------------------------------------------------ words (English + Saudi Arabic)
const AR = {
  "Mic Lab": "مختبر المايك",
  "easy_title": "جاهز في ٣ خطوات", "easy_1": "اختر مايكك", "easy_2": "خلّه يضبط على صوتك",
  "easy_2s": "اضغط الزر وتكلّم ١٢ ثانية، والباقي على البرنامج.", "easy_fit": "اضبطه على صوتي", "easy_3": "اختره في ديسكورد أو لعبتك",
  "easy_how": "<b>ديسكورد:</b> الإعدادات (الترس) ← الصوت والفيديو ← جهاز الإدخال ← <b>CABLE Output</b><br><b>لعبة:</b> من إعدادات الصوت، اختر <b>CABLE Output</b> كمايك.",
  "view_full": "العرض المتقدم", "view_easy": "العرض البسيط",
  "say_on": "مايكك شغّال. تكلّم، ولازم الشريطين يتحركون.", "say_mute": "انت مكتوم. محد يسمعك.", "say_need": "مو جاهز لسى. شوف المربع الأصفر فوق.",
  "easy_low": "صوتك واطي - قرّب من المايك", "easy_high": "صوتك عالي - ابعد عن المايك شوي",
  "One-time step: the virtual mic": "خطوة وحدة بس: المايك الافتراضي",
  "cable_why": "ديسكورد و OBS والألعاب يسمعون مختبر المايك عن طريق مايك افتراضي مجاني اسمه VB-CABLE. ثبّته مرة وحدة:",
  "cable_1": "اضغط <b>نزّل VB-CABLE</b> ونزّل الملف من موقعه الرسمي.",
  "cable_2": "فك الضغط، كلك يمين على <b>VBCABLE_Setup_x64</b> ← تشغيل كمسؤول ← Install Driver.",
  "cable_3": "أعد تشغيل الجهاز، وبعدها افتح مختبر المايك مرة ثانية.",
  "Get VB-CABLE": "نزّل VB-CABLE",
  "Check again": "شيّك مرة ثانية",
  "No microphone found": "ما نقدر نسمع المايك",
  "upd_title": "فيه تحديث جديد",
  "upd_get": "وش الجديد",
  "upd_later": "بعدين", "upd_now": "حدّث الحين", "upd_auto": "من الحين وطالع، ثبّت التحديثات لحالها لما يشتغل مختبر المايك",
  "updates_auto": "ثبّت التحديثات تلقائياً (لما يشتغل البرنامج، مو وانت تستخدمه)",
  "upd_how": "ياخذ تقريباً نص دقيقة. مايكك يوقف شوي وإعداداتك تبقى.", "upd_page": "هالإصدار ينزل من صفحته.", "upd_dl": "قاعد ينزّل... {0}٪",
  "upd_go": "قاعد يثبّت. مختبر المايك بيقفل ويفتح لحاله.", "upd_failed": "ما ضبط التحديث، ومختبر المايك باقي مثل ما كان. جرّب مرة ثانية، أو نزّله من صفحته.",
  "pcon_txt": "صوت جهازك قاعد يطلع من مايكك.", "pc_stop": "وقّفه",
  "pc_title": "شارك صوت جهازك", "pc_sub": "اللي معك يسمعون الفيديو أو الأغنية أو اللعبة اللي شغّالة عندك، تحت صوتك، وستيريو لو برنامجك يرسل المايك ستيريو. يضبط الصوت لحاله عشان ما يعلى، ويرجع مطفي كل ما يشتغل البرنامج.",
  "pc_note": "ديسكورد و Teams وبرامج المكالمات ما تنرسل أبد، عشان ربعك ما يسمعون نفسهم. لو عندك مكالمة في المتصفح أو لعبة فيها محادثة صوتية، اضغط عليها وطفّها. وفي ديسكورد طفّ عزل الضوضاء (Noise Suppression)، وإلا بيشيل الموسيقى.",
  "pc_none": "ما فيه شي شغّال الحين. شغّل فيديو أو أغنية ويطلع هنا.", "pc_which": "اللي ينرسل (اضغط عشان تطفي أو تشغّل):",
  "pc_old": "هالميزة تحتاج ويندوز ١٠ إصدار 2004 أو أحدث.", "pc_failed": "ويندوز ما سمح ناخذ الصوت. طفّها وشغّلها مرة ثانية.",
  "pk_title": "زر يشغّلها ويطفيها، حتى وانت داخل لعبة", "hk_same": "هالزر مستخدم في مختبر المايك نفسه. اختر غيره.",
  "hk_pause": "الكيبورد ما يقدر يعلّمنا إنك ضاغط Pause باستمرار. اختر زر ثاني، أو استخدمه مع الضغطة.",
  "noreach_title": "ما يسمعونك لسى", "noreach_txt": "المايك الافتراضي (VB-CABLE) ما فتح، والبرنامج قاعد يحاول. لو طوّل، سكّر برامج الصوت الثانية أو أعد تشغيل الجهاز.",
  "keybad_title": "زر الكتم ما يشتغل الحين", "keybad_txt": "برنامج ثاني يستخدم <b>{0}</b>، فلو ضغطته بيسمعونك. اختر زر غيره من العرض المتقدم، أو استخدم زر الكتم هنا.",
  "say_talk": "اضغط مع الاستمرار على {0} عشان يسمعونك.", "say_off": "مختبر المايك واقف. افتحه مرة ثانية.",
  "updates_on": "علّمني إذا نزل تحديث (يشيّك على GitHub مرة باليوم)",
  "bt_title": "مايك سماعة بلوتوث",
  "bt_txt": "لما يكون مايك سماعة البلوتوث شغّال، ويندوز يحوّل السماعة لوضع المكالمات، فيصير صوتها مثل الراديو القديم في كل البرامج. إذا عندك مايك ثاني (USB، سلك السماعة، الكاميرا)، اختاره من <b>مايكك</b> تحت.",
  "nomic_txt": "وصّل مايك، وتأكد إن ويندوز يسمح للبرامج تستخدمه: الإعدادات ← الخصوصية والأمان ← الميكروفون ← فعّل <b>السماح لتطبيقات سطح المكتب بالوصول للميكروفون</b>. وبعدها اضغط شيّك مرة ثانية.",
  "Your mic": "مايكك",
  "Others hear": "اللي يسمعونه",
  "Voice": "صوت",
  "Mute": "كتم",
  "Unmute": "فك الكتم",
  "Voice cleaner": "منظّف الصوت",
  "clean_sub": "يشيل صوت الكيبورد والمراوح والمكيف والشارع والغرفة - ويخلي صوتك.",
  "Light": "خفيف",
  "Strong": "قوي",
  "Voice tone": "نبرة الصوت",
  "Reset": "رجّعها",
  "Bass": "باس",
  "Clarity": "وضوح",
  "Air": "صفاء",
  "low_cut": "شيل الهدير (تحت 80 هرتز - خبطات المكتب والسيارات)",
  "Pitch": "طبقة الصوت",
  "Normal": "طبيعي",
  "Deeper": "أعمق",
  "Higher": "أحدّ",
  "pitch_sub": "يحافظ على طابع صوتك - الأعمق يطلع كأنه صوت أعمق، مو شريط بطيء.",
  "Level": "المستوى",
  "auto_level": "توازن تلقائي - يرفعك لو تكلمت واطي، وما يخليك تعلى بزيادة",
  "silence": "صمت تام بين الكلام - ما يطلع أي صوت وانت ساكت",
  "Mic boost": "تقوية المايك",
  "Volume": "الصوت",
  "Wide voice": "صوت واسع", "wide_sub": "صوتك يصير أوسع، كأنه حول ربعك مو من نقطة وحدة في النص. حلو للسوالف والغنا والقصص، وللألعاب الأفضل تخليه مطفي. لازم سماعات عندهم وبرنامج يرسل مايكك ستيريو، والباقين يسمعون صوتك العادي.",
  "wide_how": "قد إيش واسع", "Narrow": "ضيّق", "Extra wide": "واسع مرة", "wide_where": "وين مكانك عند ربعك", "Left": "يسار", "Right": "يمين",
  "wide_mv": "الحركة حولهم", "mv_off": "ثابت", "mv_slow": "يتحرك بهدوء", "mv_fast": "يتحرك بسرعة",
  "Hear yourself": "اسمع نفسك",
  "mon_sub": "اسمع المايك بعد التنظيف مباشرة. استخدم سماعات - السماعات الخارجية ترجّع صدى للمايك.",
  "Setup": "الإعداد",
  "Microphone": "المايك",
  "howto": "في ديسكورد أو OBS أو لعبتك، اختر <b>CABLE Output</b> كمايك.",
  "howto_vm": "يمر الصوت عبر فويس ميتر: في ديسكورد أو OBS اختر <b>Voicemeeter Out B1</b> كمايك (وفعّل B1 على خانة Voicemeeter Input).",
  "autostart": "شغّله مع ويندوز (في شريط المهام جنب الساعة)",
  "Windows sound settings": "إعدادات الصوت في ويندوز",
  "Quit": "اقفل",
  "Live": "شغّال", "Muted": "مكتوم", "Setup needed": "يحتاج إعداد", "Not running": "متوقف",
  "Too quiet - raise Mic boost": "واطي - ارفع تقوية المايك",
  "Too loud - lower Mic boost": "عالي - نزّل تقوية المايك",
  "clipping": "المايك نفسه عالي مرة! نزّل مستوى المايك من المايك نفسه أو من ويندوز",
  "instead_title": "مايكك مو موصول",
  "instead_txt": "{0} مو موصول، فالبرنامج يستخدم <b>{1}</b> لين يرجع.",
  "noarrive_title": "ممكن ما يسمعونك",
  "noarrive_txt": "صوتك انرسل بس ما وصل شي للمايك الافتراضي (CABLE Output). تأكد إنه مو مكتوم في إعدادات الصوت في ويندوز، وبعدها اضغط شيّك مرة ثانية.",
  "nosave_title": "التغيير ما انحفظ",
  "nosave_txt": "ممكن يروح بعد إعادة التشغيل. غيّره مرة ثانية عشان يحاول يحفظه.",
  "undo_txt": "إعداداتك الخاصة تبدّلت.", "Undo": "رجّع إعداداتي", "Keep": "خلّها كذا",
  "monlost": "هالسماعات مو موصولة الحين. الصوت يرجع لحاله لما توصّلها.",
  "missing": "{0} (مو موصول)",
  "My sounds": "أصواتي", "snd_new": "+ احفظ هالصوت", "Save": "احفظ", "Cancel": "إلغاء", "snd_ph": "اسم الصوت، مثل: ألعاب",
  "snd_diff": "غيّرت شي بعد ما اخترت \"{0}\".", "snd_upd": "حدّث \"{0}\"", "snd_del": "احذف \"{0}\"", "snd_sure": "متأكد؟ اضغط مرة ثانية",
  "snd_dup": "هالاسم موجود",
  "Voice Check": "فحص الصوت", "Start": "ابدأ",
  "vc_sub": "تكلّم ١٢ ثانية والبرنامج يضبط نفسه على صوتك ومايكك وغرفتك. ما يسمع إلا لما تضغط ابدأ، والتسجيل ما ينحفظ أبد.",
  "vc_read": "\"مساء الخير يا جماعة. سرت ست خطوات سريعة للسوق، واشتريت خبز وجبن وشاي. بعض الأيام صوتها عالي وبعضها هادي، بس هذا صوتي الطبيعي وأنا أسولف.\"",
  "vc_quiet": "خلّك ساكت شوي... {0}", "vc_talk": "الحين تكلّم عادي! {0}", "vc_work": "قاعد يضبط صوتك...",
  "vc_keep": "خلّ الصوت الجديد", "vc_drop": "أبقى على صوتي",
  "vc_before": "▶ قبل", "vc_after": "▶ بعد", "vc_stopb": "■ وقّف",
  "vc_nophones": "ما فيه سماعات يشغّل عليها. شيّك على \"اسمع نفسك\" تحت.",
  "vc_same": "صوتك الحالي مناسب لك، ما يحتاج تغيير.",
  "room_quiet": "غرفتك هادية", "room_some": "غرفتك فيها شوية ضجة", "room_loud": "غرفتك مزعجة",
  "mic_good": "مايكك مستواه ممتاز", "mic_quiet": "مايكك واطي، فارتفعت التقوية", "mic_loud": "مايكك نفسه عالي مرة - نزّل مستواه من المايك أو من ويندوز وأعد الفحص",
  "err_no_mic": "المايك توقّف أثناء الفحص. جرّب مرة ثانية.", "err_no_voice": "ما سمعت كلام واضح. قرّب من المايك وجرّب مرة ثانية.",
  "err_nothing": "المايك ما يرسل أي صوت. تأكد إنه مو مكتوم.", "err_failed": "ما ضبط الفحص. جرّب مرة ثانية.",
  "Mute key": "زر الكتم", "Remove": "شيله", "hk_none": "اختر زر", "hk_wait": "اضغط الزر... (Esc إلغاء)",
  "hk_sub": "زر واحد يكتم مايكك وانت داخل أي لعبة أو برنامج.",
  "hk_press": "ضغطة: يكتم / يفك الكتم", "hk_mute": "ضغط مستمر: مكتوم طول ما انت ضاغط", "hk_talk": "ضغط مستمر: يسمعونك بس وانت ضاغط",
  "hk_sound": "صوت خفيف في سماعتك لما ينكتم أو ينفك",
  "hk_taken": "برنامج ثاني يستخدم هالزر. اختر غيره.", "hk_no": "هالزر ما ينفع. اختر F1 - F11 مثلاً، أو حرف مع Ctrl أو Alt.",
  "Strength": "التنظيف", "Tone": "النبرة",
  "health": "التأخير تقريباً {0} ملي ثانية · {1}", "gaps0": "بدون تقطيع", "gaps1": "تقطيع واحد من بداية التشغيل", "gapsn": "{0} تقطيعات من بداية التشغيل",
  "Good level": "مستوى ممتاز",
  "removed": "انشال {0} ديسيبل من الضجة",
  "cpu": "المعالج {0}٪",
  "Default speakers / headphones": "السماعات الافتراضية",
  "Windows default mic": "مايك ويندوز الافتراضي",
  "natural": "طبيعي", "warm": "دافي", "clear": "واضح", "radio": "راديو", "podcast": "بودكاست", "phone": "تلفون",
  "studio": "ستوديو", "broadcast": "إذاعة",
  "Studio sound": "صوت ستوديو",
  "studio_sub": "ضغطة وحدة: سلسلة صوت احترافية - نظيف، دافي، واضح، متوازن",
  "On": "شغّال",
  "Mic quality": "جودة المايك",
  "Gate": "بوابة", "Compressor": "ضاغط", "De-esser": "مخفف السين", "Warmth": "دفا",
  "gate open": "البوابة مفتوحة", "gate closed": "البوابة مسكّرة",
  "comp": "ضغط {0} ديسيبل", "deess": "السين {0} ديسيبل",
  "q_sub": "البوابة تسكّر المايك بين الكلام · الضاغط يوازن كل جملة · مخفف السين ينعّم حرف السين الحاد · الدفا يضيف غنى مثل الشريط.",
  "Accent": "لون التطبيق",
  "tip": "دبل كلك على أي شريط يرجّعه · Ctrl+M يكتم",
};
const EN = { "removed": "{0} dB of noise removed", "cpu": "CPU {0}%", natural: "Natural", warm: "Warm", clear: "Clear",
  radio: "Radio", podcast: "Podcast", phone: "Phone", studio: "Studio", broadcast: "Broadcast",
  comp: "comp {0} dB", deess: "s {0} dB", missing: "{0} (not connected)",
  snd_ph: "Name, for example: Gaming", snd_diff: "You changed something since you chose \"{0}\".", snd_upd: "Update \"{0}\"", snd_del: "Delete \"{0}\"",
  snd_sure: "Sure? Click again", snd_dup: "That name exists",
  vc_quiet: "Stay quiet for a moment... {0}", vc_talk: "Now talk normally! {0}", vc_work: "Fitting your sound...",
  vc_before: "▶ Before", vc_after: "▶ After", vc_stopb: "■ Stop", vc_same: "Your sound already fits you. Nothing needs changing.",
  room_quiet: "Your room is quiet", room_some: "Your room has some noise", room_loud: "Your room is noisy",
  mic_good: "your mic's level is good", mic_quiet: "your mic is quiet, so its boost went up",
  mic_loud: "your mic itself is too loud - turn it down on the mic or in Windows, then check again",
  err_no_mic: "The mic stopped during the check. Try again.", err_no_voice: "I couldn't hear clear talking. Move closer to the mic and try again.",
  err_nothing: "The mic sends no sound at all. Check that it isn't muted.", err_failed: "The check didn't work. Try again.",
  hk_none: "Choose a key", hk_wait: "Press the key... (Esc cancels)", hk_taken: "Another program uses that key. Choose a different one.",
  hk_no: "That key can't be used. Try F1 - F11, or a letter together with Ctrl or Alt.",
  easy_how: "<b>Discord:</b> Settings (the gear) → Voice &amp; Video → Input Device → <b>CABLE Output</b><br><b>A game:</b> in its sound settings, choose <b>CABLE Output</b> as the microphone.",
  upd_how: "It takes about half a minute. Your mic pauses, and your settings stay.", upd_page: "Get this version from its page.", upd_dl: "Downloading... {0}%",
  upd_go: "Installing. The Mic Lab closes and opens again by itself.", upd_failed: "The update didn't work, and your Mic Lab is as it was. Try again, or get it from its page.",
  hk_same: "The Mic Lab already uses that key for something else. Choose a different one.",
  hk_pause: "Keyboards can't tell us that Pause is being held down. Choose another key, or use it with Press.",
  pc_none: "Nothing is playing right now. Start a video or a song and it shows up here.", pc_which: "Being shared (click to switch one off or on):",
  pc_old: "This needs Windows 10 version 2004 or newer.", pc_failed: "Windows didn't let us take the sound. Switch it off and on again.",
  keybad_txt: "Another program uses <b>{0}</b>, so pressing it doesn't mute you. Choose a different key in the Advanced view, or use the Mute button here.",
  say_talk: "Hold {0} to talk.", say_off: "The Mic Lab has stopped. Open it again.",
  view_full: "Advanced view", view_easy: "Simple view", say_on: "Your mic is on. Talk, and both bars should move.",
  say_mute: "You're muted. Nobody can hear you.", say_need: "Not ready yet. See the yellow box above.",
  easy_low: "Too quiet - move closer to the mic", easy_high: "Too loud - move back a little",
  health: "Delay about {0} ms · {1}", gaps0: "no dropouts", gaps1: "1 dropout since it started", gapsn: "{0} dropouts since it started",
  clipping: "Your mic itself is too loud! Turn it down on the mic or in Windows",
  mv_off: "Stays still", mv_slow: "Moves slowly", mv_fast: "Moves fast",
  instead_txt: "{0} isn't connected, so the Mic Lab uses <b>{1}</b> until it's back." };
function T(k, ...a) {
  let s = LANG === "ar" ? (AR[k] ?? EN[k] ?? k) : (EN[k] ?? k);
  a.forEach((v, i) => { s = s.replace("{" + i + "}", v); });
  return s;
}
function translate() {
  document.documentElement.lang = LANG;
  document.documentElement.dir = LANG === "ar" ? "rtl" : "ltr";
  $$("[data-t]").forEach(el => {
    if (!el.dataset.en) el.dataset.en = el.innerHTML;
    el.innerHTML = LANG === "ar" && AR[el.dataset.t] ? AR[el.dataset.t] : el.dataset.en;
  });
  $("#lang").textContent = LANG === "ar" ? "EN" : "ع";
  $("#tb-lang").textContent = LANG === "ar" ? "EN" : "ع";
  if (S) draw(S);
}

// ------------------------------------------------------------------ talking to the app
async function api(path, body) {
  const r = await fetch(path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json", "X-Mic-Lab": "1" }, body: JSON.stringify(body) });
  if (!r.ok) throw new Error(path + " " + r.status);
  return r.json();
}
let pending = {}, timer = null;
function set(k, v) {
  pending[k] = v;
  clearTimeout(timer);
  timer = setTimeout(async () => {
    const p = pending; pending = {};
    try { S = await api("/api/set", p); draw(S); }
    catch (e) { $("#nosave").classList.remove("hidden"); }
  }, 120);
}

// "Studio sound" and the Reset buttons replace your own settings: remember them, so one click brings them back
// (also after the window was closed). Moving one of those controls yourself means you're going on from there.
let undo = null;
try { undo = JSON.parse(localStorage.getItem("undo")); } catch (e) {}
function keepUndo(v) {
  undo = v;
  try { v ? localStorage.setItem("undo", JSON.stringify(v)) : localStorage.removeItem("undo"); } catch (e) {}
  $("#undo").classList.toggle("hidden", !undo);
}
function replaceAll(vals) {
  if (!S) return;
  const old = {};
  for (const [k, v] of Object.entries(vals)) if (S.settings[k] !== v) old[k] = S.settings[k];
  if (!Object.keys(old).length) return;
  keepUndo({ ...old, ...(undo || {}) });                 // two in a row: back to how it was before the first
  for (const [k, v] of Object.entries(vals)) set(k, v);
}

// ------------------------------------------------------------------ simple view (the default) / advanced view
let simple = true;
function view(on) {
  simple = on;
  document.body.classList.toggle("simple", on);
  txt($("#view"), T(on ? "view_full" : "view_easy"));
  barW = 0;                                               // the meters are drawn at their new width
}
function firstView() {                                    // simple, unless you chose the advanced one yourself
  let v = null;
  try { v = localStorage.getItem("mode"); } catch (e) {}
  view(v !== "advanced");
}

// ------------------------------------------------------------------ my sounds
let lastSound = null, sure = 0;
try { lastSound = localStorage.getItem("sound"); } catch (e) {}
function choose(name) { lastSound = name; sure = 0; try { localStorage.setItem("sound", name); } catch (e) {} }
async function post(path, body) {
  try { S = await api(path, body); draw(S); return true; }
  catch (e) { $("#nosave").classList.remove("hidden"); return false; }
}
function drawSounds(st) {
  const list = st.sounds || [];
  $("#sounds_card").classList.toggle("none", !list.length);
  $("#sounds_card").classList.toggle("hidden", !st.sounds);              // (an older engine doesn't know them)
  const html = list.map((x, i) => `<button class="chip ${x.on ? "on" : ""}" data-snd="${i}">${esc(x.name)}</button>`).join("");
  const el = $("#sounds");
  if (el.dataset.h !== html) { el.innerHTML = html; el.dataset.h = html; }
  $$("[data-snd]").forEach(b => b.onclick = () => {
    const x = S.sounds[+b.dataset.snd];
    choose(x.name);
    if (S.sounds.some(o => o.on)) keepUndo(null);                         // what you had is saved: nothing to lose
    else {
      const old = {};
      for (const k of Object.keys(x.v)) if (S.settings[k] !== x.v[k]) old[k] = S.settings[k];
      keepUndo({ ...old, ...(undo || {}) });
    }
    post("/api/sounds", { do: "use", name: x.name });
  });
  const on = list.find(x => x.on);
  if (on) lastSound = on.name;
  const cur = list.find(x => x.name === lastSound);
  $("#snd_new").classList.toggle("hidden", !!on || !!st.sounds_full);
  $("#snd_edit").classList.toggle("hidden", !cur || !$("#snd_form").classList.contains("hidden"));
  if (cur) {
    txt($("#snd_diff"), on ? "" : T("snd_diff", cur.name));
    $("#snd_diff").classList.toggle("hidden", !!on);
    $("#snd_upd").classList.toggle("hidden", !!on);
    txt($("#snd_upd"), T("snd_upd", cur.name));
    const s2 = performance.now() < sure;
    txt($("#snd_del"), s2 ? T("snd_sure") : T("snd_del", cur.name));
    $("#snd_del").classList.toggle("sure", s2);
  }
}
function wireSounds() {
  const form = on => { $("#snd_form").classList.toggle("hidden", !on); if (S) drawSounds(S); if (on) { $("#snd_name").placeholder = T("snd_ph"); $("#snd_name").value = ""; $("#snd_name").focus(); } };
  $("#snd_new").onclick = () => form(true);
  $("#snd_no").onclick = () => form(false);
  $("#snd_save").onclick = async () => {
    const n = $("#snd_name").value.trim().replace(/\s+/g, " ");
    if (!n) return $("#snd_name").focus();
    if (S.sounds.some(x => x.name.toLowerCase() === n.toLowerCase())) { $("#snd_name").value = ""; $("#snd_name").placeholder = T("snd_dup"); return; }
    choose(n);
    if (await post("/api/sounds", { do: "save", name: n })) form(false);
  };
  $("#snd_name").addEventListener("keydown", e => { if (e.key === "Enter") $("#snd_save").click(); if (e.key === "Escape") form(false); });
  $("#snd_upd").onclick = () => post("/api/sounds", { do: "update", name: lastSound });
  $("#snd_del").onclick = () => {
    if (performance.now() >= sure) { sure = performance.now() + 4000; drawSounds(S); setTimeout(() => S && drawSounds(S), 4100); return; }
    sure = 0;
    post("/api/sounds", { do: "delete", name: lastSound });
  };
}

// ------------------------------------------------------------------ voice check
let vc = { step: "" };
const label = k => ({ input_gain: T("Mic boost"), strength: T("Strength") === "Strength" ? "Cleaner" : T("Strength"), tone: T("Tone"), bass: T("Bass"), clarity: T("Clarity"), air: T("Air"),
  gate: T("Gate"), compressor: T("Compressor"), deess: T("De-esser"), warmth: T("Warmth") })[k];
function changes(r) {                                   // what's different from your settings now, in words
  return Object.entries(r.settings).filter(([k, v]) => label(k) && (typeof v === "number" ? Math.abs(v - S.settings[k]) > 0.011 : v !== S.settings[k]))
    .map(([k, v]) => label(k) + " " + (k === "tone" ? T(v) : SLIDERS[k](v)));
}
function drawCheck(c) {
  $("#vc").classList.toggle("hidden", !c);
  if (!c || !S) return;
  const key = JSON.stringify([c.step, c.left, c.playing, c.error, LANG, c.result, c.step === "done" ? S.settings : 0]);
  if (vc.key === key) return;
  vc = { key, step: c.step, result: c.result, playing: c.playing };
  const live = ["quiet", "talk", "work"].includes(c.step);
  $("#vc").classList.toggle("busy", live || c.step === "done" || c.step === "error");
  $("#easy_fit").disabled = live;
  $("#vc_live").classList.toggle("hidden", !live);
  $("#vc_done").classList.toggle("hidden", c.step !== "done");
  $("#vc_go").classList.toggle("hidden", live || c.step === "done");
  $("#vc_read").classList.toggle("hidden", c.step === "work");
  const sub = $("#vc_sub");
  sub.classList.toggle("hidden", live || c.step === "done");
  sub.classList.toggle("warnt", c.step === "error");
  sub.innerHTML = c.step === "error" ? T("err_" + c.error) : LANG === "ar" ? AR.vc_sub : sub.dataset.en || sub.innerHTML;
  if (live) { $("#vc_say").className = "vc-say " + c.step; txt($("#vc_say"), T("vc_" + c.step, c.left)); }
  if (c.step === "done") {
    const i = c.result.info, list = changes(c.result);
    txt($("#vc_found"), T("room_" + i.room) + (LANG === "ar" ? "، و" : ", ") + T("mic_" + i.mic) + ".");
    $("#vc_list").innerHTML = (list.length ? list : [T("vc_same")]).map(t => `<span class="act">${esc(t)}</span>`).join("");
    for (const [id, w] of [["#vc_a", "before"], ["#vc_b", "after"]]) {
      txt($(id), c.playing === w ? T("vc_stopb") : T("vc_" + w));
      $(id).classList.toggle("playing", c.playing === w);
    }
    $("#vc_nophones").classList.toggle("hidden", c.error !== "no_phones");
  }
}
function wireCheck() {
  const go = body => api("/api/check", body).then(st => { S = st; draw(S); }).catch(() => {});
  $("#vc_go").onclick = () => go({ do: "start" });
  $("#easy_fit").onclick = async () => { await go({ do: "start" }); $("#vc").scrollIntoView({ block: "center" }); };
  $("#vc_stop").onclick = $("#vc_drop").onclick = () => go({ do: "close" });
  for (const [id, w] of [["#vc_a", "before"], ["#vc_b", "after"]]) $(id).onclick = () => go({ do: "play", what: vc.playing === w ? "" : w });
  $("#vc_keep").onclick = async () => { const r = vc.result; await go({ do: "close" }); if (r) replaceAll(r.settings); };
}

// ------------------------------------------------------------------ the keys: mute, and your PC's sound on / off
let listening = "";                                    // which of them is being chosen right now
const KEYS = { hotkey: { set: "#hk_set", off: "#hk_off", bad: "#hk_bad", err: "hotkey_error", other: "pc_key" },
               pc_key: { set: "#pk_set", off: "#pk_off", bad: "#pk_bad", err: "pc_key_error", other: "hotkey" } };
const KEYNAME = { NumpadMultiply: "Num *", NumpadAdd: "Num +", NumpadSubtract: "Num -", NumpadDecimal: "Num .", NumpadDivide: "Num /", PageUp: "Page Up", PageDown: "Page Down",
  ScrollLock: "Scroll Lock", Backquote: "`", Minus: "-", Equal: "=", BracketLeft: "[", BracketRight: "]", Backslash: "\\", Semicolon: ";", Quote: "'", Comma: ",", Period: ".", Slash: "/" };
const keyText = h => h.split("+").map(k => KEYNAME[k] || k.replace(/^Key|^Digit/, "").replace(/^Numpad(\d)$/, "Num $1")).join(" + ");
function drawKey(st) {
  const s = st.settings, has = "hotkey" in s && s.hotkey !== undefined && s.hotkey !== null;
  $("#hk_set").closest(".card").classList.toggle("hidden", !has);
  if (!has) return;
  for (const [k, d] of Object.entries(KEYS)) {
    const now = listening === k, err = st[d.err];
    txt($(d.set), now ? T("hk_wait") : s[k] ? keyText(s[k]) : T("hk_none"));
    $(d.set).classList.toggle("wait", now);
    $(d.off).classList.toggle("hidden", !s[k] || now);
    if (!listening && err) { txt($(d.bad), T(err === "pause" ? "hk_pause" : "hk_taken")); $(d.bad).classList.remove("hidden"); }
    else if (!$(d.bad).dataset.no) $(d.bad).classList.add("hidden");
  }
  if (document.activeElement !== $("#hotkey_mode")) $("#hotkey_mode").value = s.hotkey_mode;
  $("#hotkey_sound").checked = !!s.hotkey_sound;
}
function listen(which) {
  listening = which;
  for (const d of Object.values(KEYS)) delete $(d.bad).dataset.no;
  api("/api/hotkey", { listen: !!which }).catch(() => {});
  if (S) drawKey(S);
  clearTimeout(listen.t);
  if (which) listen.t = setTimeout(() => listen(""), 14000);
}
async function gotKey(e) {
  e.preventDefault(); e.stopPropagation();
  if (e.code === "Escape") return listen("");
  if (/^(Control|Shift|Alt|Meta|OS)/.test(e.code) || e.repeat) return;   // wait for the real key
  const h = [e.ctrlKey && "Ctrl", e.altKey && "Alt", e.shiftKey && "Shift", e.code].filter(Boolean).join("+");
  clearTimeout(listen.t);
  const k = listening, d = KEYS[k], same = h === S.settings[d.other];
  listening = "";
  if (!same) await post("/api/set", { [k]: h });
  const ok = !same && S.settings[k] === h;
  if (!ok) {
    api("/api/hotkey", { listen: false }).catch(() => {});
    drawKey(S);
    $(d.bad).dataset.no = 1; txt($(d.bad), T(same ? "hk_same" : "hk_no")); $(d.bad).classList.remove("hidden");
  }
  else setTimeout(async () => { try { S = await api("/api/state"); draw(S); } catch (e2) {} }, 300);     // did Windows give it to us?
}
function wireKey() {
  for (const [k, d] of Object.entries(KEYS)) {
    $(d.set).onclick = e => { e.currentTarget.blur(); listen(listening === k ? "" : k); };
    $(d.off).onclick = () => { delete $(d.bad).dataset.no; set(k, ""); };
  }
  $("#hotkey_mode").onchange = e => { set("hotkey_mode", e.target.value); e.target.blur(); };
  $("#hotkey_sound").onchange = e => set("hotkey_sound", e.target.checked);
  document.addEventListener("keydown", e => { if (listening) gotKey(e); }, true);
}

// ------------------------------------------------------------------ drawing
const SLIDERS = {
  strength: v => Math.round(v * 100) + "%",
  bass: v => (v > 0 ? "+" : "") + v + " dB", clarity: v => (v > 0 ? "+" : "") + v + " dB", air: v => (v > 0 ? "+" : "") + v + " dB",
  pitch: v => (v > 0 ? "+" : "") + v + (LANG === "ar" ? "" : " st"),
  input_gain: v => (v > 0 ? "+" : "") + v + " dB", output_gain: v => (v > 0 ? "+" : "") + v + " dB",
  monitor_volume: v => Math.round(v * 100) + "%",
  pc_volume: v => Math.round(v * 100) + "%",
  gate: v => Math.round(v * 100) + "%", compressor: v => Math.round(v * 100) + "%",
  deess: v => Math.round(v * 100) + "%", warmth: v => Math.round(v * 100) + "%",
  wide_width: v => Math.round(v * 100) + "%",
  wide_place: v => Math.abs(v) < 0.01 ? "0" : v < 0 ? "← " + Math.round(-v * 100) : Math.round(v * 100) + " →",
};
const accent = a => { document.documentElement.dataset.accent = document.body.dataset.accent = a || "default"; };
const ACCENT_COLORS = { default: ["#8b5cf6", "#22d3ee"], sunset: ["#f97316", "#ec4899"], lime: ["#84cc16", "#22d3ee"],
  ice: ["#60a5fa", "#a78bfa"], gold: ["#f59e0b", "#fde68a"] };
function fillRange(el) {
  const v = (el.value - el.min) / (el.max - el.min) * 100;
  el.style.setProperty("--v", v + "%");
}
function studioOn(st) {
  return Object.entries(st.studio).every(([k, v]) => typeof v === "number" ? Math.abs(st.settings[k] - v) < 0.011 : st.settings[k] === v);
}
const esc = n => String(n).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/"/g, "&quot;");
function fill(sel, items, current, defLabel) {
  const el = $(sel);
  const opts = [`<option value="">${defLabel}</option>`].concat(items.map(n => `<option value="${esc(n)}">${esc(n)}</option>`));
  if (current && !items.includes(current)) {              // chosen, but not plugged in: show that instead of "default"
    opts.push(`<option value="${esc(current)}">${esc(T("missing", current))}</option>`);
    items = items.concat(current);
  }
  const html = opts.join("");
  if (el.dataset.h !== html) { el.innerHTML = html; el.dataset.h = html; }
  el.value = items.includes(current) ? current : "";
}
function draw(st) {
  const s = st.settings;
  for (const k of Object.keys(SLIDERS)) {
    const el = $("#" + k);
    if (document.activeElement !== el) el.value = s[k];
    $("#o_" + k).textContent = SLIDERS[k](+el.value);
    fillRange(el);
  }
  for (const k of ["clean_on", "low_cut", "auto_level", "monitor", "silence", "wide"]) $("#" + k).checked = !!s[k];
  $("#wide_more").classList.toggle("hidden", !s.wide || s.wide_width === undefined);      // (an older engine doesn't know them)
  $("#wide_moves").innerHTML = ["off", "slow", "fast"].map(m => `<button class="chip ${s.wide_move === m ? "on" : ""}" data-move="${m}">${T("mv_" + m)}</button>`).join("");
  $$("[data-move]").forEach(b => b.onclick = () => set("wide_move", b.dataset.move));
  $("#autostart").checked = !!st.autostart;
  accent(s.accent);
  $("#accents").innerHTML = st.accents.map(a => `<button class="${(s.accent || "default") === a ? "on" : ""}" data-accent="${a}" title="${a}"
    style="background:linear-gradient(135deg,${ACCENT_COLORS[a][0]},${ACCENT_COLORS[a][1]})"></button>`).join("");
  $$("#accents [data-accent]").forEach(b => b.onclick = () => { accent(b.dataset.accent); set("accent", b.dataset.accent); });
  $("#studio").classList.toggle("on", studioOn(st));
  $("#tones").innerHTML = st.tones.map(t => `<button class="chip ${s.tone === t ? "on" : ""}" data-tone="${t}">${T(t)}</button>`).join("");
  $$("[data-tone]").forEach(b => b.onclick = () => set("tone", b.dataset.tone));
  for (const el of ["#mic", "#mic2"]) fill(el, st.mics, s.mic, T("Windows default mic"));
  fill("#monitor_device", st.outputs, s.monitor_device, T("Default speakers / headphones"));
  $("#cable").classList.toggle("hidden", !!st.cable_found);
  const micErr = st.status.error === "no_mic" || String(st.status.error).startsWith("mic_failed");
  $("#nomic").classList.toggle("hidden", !micErr);
  const instead = st.status.running && st.status.instead_of;
  $("#instead").classList.toggle("hidden", !instead);
  if (instead) $("#instead_txt").innerHTML = T("instead_txt", esc(instead), esc(st.status.input));
  $("#noarrive").classList.toggle("hidden", st.status.arrives !== false);
  $("#nosave").classList.toggle("hidden", !st.save_failed);
  $("#monlost").classList.toggle("hidden", !(s.monitor && st.status.monitor_lost));
  $("#undo").classList.toggle("hidden", !undo);
  $("#btmic").classList.toggle("hidden", !(st.status.running && st.status.handsfree));
  drawUpdate(st.update || {});
  drawPc(st.pc);
  $("#noreach").classList.toggle("hidden", !(st.status.running && st.cable_found && !st.status.cable));
  $("#keybad").classList.toggle("hidden", !(st.hotkey_error && s.hotkey));
  if (s.hotkey) $("#keybad_txt").innerHTML = st.hotkey_error === "pause" ? T("hk_pause") : T("keybad_txt", esc(keyText(s.hotkey)));
  $("#howto").classList.toggle("hidden", !st.cable_found);
  $("#howto").innerHTML = st.cable_kind === "voicemeeter"
    ? (LANG === "ar" ? AR.howto_vm : "Going through Voicemeeter: in Discord or OBS choose <b>Voicemeeter Out B1</b> as the mic (and turn on B1 on the Voicemeeter Input strip).")
    : (LANG === "ar" ? AR.howto : "In Discord, OBS or your game, choose <b>CABLE Output</b> as the microphone.");
  $("#howto2").innerHTML = st.cable_kind === "voicemeeter" ? $("#howto").innerHTML : T("easy_how");
  txt($("#view"), T(simple ? "view_full" : "view_easy"));
  drawSounds(st);
  drawCheck(st.check);
  drawKey(st);
  if (muteNow === null) muteNow = s.mute;
  liveState(st.status, muteNow, st.cable_found, s.mute);
}
function drawUpdate(up) {
  const busy = up.step === "get" || up.step === "go";
  $("#upd").classList.toggle("hidden", !up.available);
  txt($("#upd_v"), up.available ? "v" + up.version : "");
  txt($("#upd_txt"), up.step === "get" ? T("upd_dl", up.pct || 0) : up.step === "go" ? T("upd_go") : up.step === "failed" ? T("upd_failed") : T(up.can ? "upd_how" : "upd_page"));
  $("#upd_b").classList.toggle("hidden", busy);
  $("#upd_a").classList.toggle("hidden", busy || !up.can || !!up.auto);
  $("#upd_now").classList.toggle("hidden", !up.can);
  $("#upd_get").className = up.can ? "ghost" : "primary";
  $("#upd_auto").checked = $("#updates_auto").checked = !!up.auto;
  $("#updates_on").checked = up.on !== false;
}
function drawPc(pc) {
  $("#pc_card").classList.toggle("hidden", !pc);
  $("#pcon").classList.toggle("hidden", !(pc && pc.on));
  if (!pc) return;
  $("#pc_on").checked = pc.on;
  $("#pc_more").classList.toggle("hidden", !pc.on && !pc.error);
  const say = $("#pc_say");
  txt(say, pc.error === "old_windows" ? T("pc_old") : pc.error ? T("pc_failed") : T(pc.apps.length ? "pc_which" : "pc_none"));
  say.classList.toggle("warnt", !!pc.error);
  const html = pc.apps.map((x, i) => `<button class="chip ${x.on ? "on" : ""}" data-pc="${i}">${esc(x.name)}</button>`).join("");
  const el = $("#pc_apps");
  if (el.dataset.h !== html) { el.innerHTML = html; el.dataset.h = html; }
  $$("[data-pc]").forEach(b => b.onclick = () => { const x = pc.apps[+b.dataset.pc]; post("/api/pcsound", { app: x.name, share: !x.on }); });
}
let muteNow = null;                                     // is nothing going out right now? (the button, or the mute key)
function liveState(status, mute, cable, button) {
  const p = $("#live");
  let cls = "on", txt = "Live";
  if (!status.running) { cls = "need"; txt = "Not running"; }
  else if (!cable || !status.cable) { cls = "need"; txt = "Setup needed"; }
  if (mute) { cls = "mute"; txt = "Muted"; }
  if (p.dataset.k !== cls + txt + LANG) {                          // only when it changes (was every 60 ms)
    p.dataset.k = cls + txt + LANG;
    p.className = "pill " + cls;
    p.innerHTML = "<i></i><b></b>";
    p.querySelector("b").textContent = T(txt);
  }
  const talk = S && S.settings.hotkey_mode === "talk" && S.settings.hotkey && !button && cls === "mute";      // push to talk: not "muted", waiting
  txt_($("#say"), talk ? T("say_talk", keyText(S.settings.hotkey)) : T("say_" + cls));
  $("#say").className = "say easy " + cls;
  // the title bar chip: Live · your mic
  const chip = $("#tb-live");
  if (chip.className !== "tb-chip " + cls) chip.className = "tb-chip " + cls;
  const mic = status.input ? status.input.replace(/^Microphone \((.*)\)$/, "$1") : "";
  txt_($("#tb-live-t"), T(txt) + (cls === "on" && mic ? " · " + mic : ""));
  const m = $("#mute");
  m.classList.toggle("on", !!button);
  txt_(m, T(button ? "Unmute" : "Mute"));
}

// meters: -60 dB .. 0 dB -> 0..100 %
const pct = d => Math.max(0, Math.min(100, (d + 60) / 60 * 100));
const hold = { in: -90, out: -90 }, holdT = { in: 0, out: 0 };
let voiceRms = -90, clipSeen = null;
// 22 Dec ("can we optimize it"): the meters only touch the page when something visibly changed, never ask the page
// for its layout, and stop completely while the window is minimised or hidden behind others
const shown = {};
function txt_(el, val) { txt(el, val); }
function txt(el, val) { val = String(val); if (el.textContent !== val) el.textContent = val; }
function put(el, key, prop, val) {
  if (shown[key] === val) return;
  shown[key] = val;
  if (prop === "text") el.textContent = val; else el.style.setProperty(prop, val);
}
let barW = 0;
function meter(which, rms, peak) {
  const bar = $("#m_" + which), pk = $("#p_" + which);
  if (!barW) barW = bar.parentElement.clientWidth;
  put(bar, "w" + which, "--w", barW + "px");
  put(bar, "b" + which, "width", (Math.round(pct(rms + 6) * 2) / 2) + "%");   // rms + 6 dB reads like a peak-ish VU
  const now = performance.now();
  if (peak > hold[which] || now - holdT[which] > 1200) { hold[which] = peak; holdT[which] = now; }
  const rtl = document.documentElement.dir === "rtl";
  if (shown["dir" + which] !== rtl) { shown["dir" + which] = rtl; pk.style[rtl ? "left" : "right"] = ""; delete shown["p" + which + rtl]; }
  put(pk, "p" + which + rtl, rtl ? "right" : "left", (Math.round(pct(hold[which]) * 2) / 2) + "%");
  put($("#v_" + which), "v" + which, "text", rms < -85 ? "-∞" : Math.round(rms) + " dB");
}
window.addEventListener("resize", () => { barW = 0; });
async function tick() {
  if (document.hidden) { setTimeout(tick, 500); return; }          // minimised / hidden: no meters, nearly no work
  try {
    const m = await api("/api/meter");
    const st = m.stats;
    meter("in", st.in_rms, st.in_peak);
    meter("out", st.out_rms, st.out_peak);
    $("#voice").classList.toggle("on", !!st.voice);
    if (st.voice) voiceRms = voiceRms < -85 ? st.in_rms : voiceRms * 0.9 + st.in_rms * 0.1;
    const h = $("#hint");
    if (clipSeen === null || st.clips < clipSeen) clipSeen = st.clips;       // from before the window opened: old news
    if (st.clips > clipSeen) { clipSeen = st.clips; h.className = "hint bad"; txt(h, T("clipping")); h.dataset.t0 = performance.now(); }
    else if (!h.dataset.t0 || performance.now() - h.dataset.t0 > 2500) {
      if (voiceRms < -85) { txt(h, ""); }
      else if (voiceRms < -42) { h.className = "hint warn"; txt(h, T(simple ? "easy_low" : "Too quiet - raise Mic boost")); }
      else if (st.in_peak > -2) { h.className = "hint warn"; txt(h, T(simple ? "easy_high" : "Too loud - lower Mic boost")); }
      else { h.className = "hint good"; txt(h, T("Good level")); }
    }
    txt($("#removed"), st.removed > 0.5 ? T("removed", st.removed.toFixed(0)) : "");
    if (S) {
      const g = $("#a_gate");
      txt(g, S.settings.gate > 0.001 ? T(st.gate_open ? "gate open" : "gate closed") : "");
      g.classList.toggle("hot", S.settings.gate > 0.001 && !st.gate_open);
      const c = $("#a_comp");
      txt(c, S.settings.compressor > 0.001 ? T("comp", st.comp_db > 0.05 ? (-st.comp_db).toFixed(1) : "0.0") : "");
      c.classList.toggle("hot", st.comp_db > 1);
      const d = $("#a_deess");
      txt(d, S.settings.deess > 0.001 ? T("deess", st.deess_db > 0.05 ? "-" + Math.abs(st.deess_db).toFixed(1) : "0.0") : "");
      d.classList.toggle("hot", st.deess_db > 1);
    }
    txt($("#foot"), `v${S ? S.version : ""} · ${T("cpu", m.status.cpu)}`);
    muteNow = m.mute;
    if (S) {
      const b = m.mute_button === undefined ? m.mute : m.mute_button;
      S.settings.mute = b;                                              // the key may have changed it meanwhile
      liveState(m.status, m.mute, S.cable_found, b);
    }
    drawCheck(m.check);
    if (m.update && S && S.update && S.update.available && (m.update[0] || S.update.step) && (m.update[0] !== S.update.step || m.update[1] !== S.update.pct)) {
      if (m.update[0]) { S.update.step = m.update[0]; S.update.pct = m.update[1]; drawUpdate(S.update); }
    }
    if (m.delay !== undefined && m.status.running) {
      const g = m.status.gaps || 0;
      txt($("#health"), T("health", Math.round(m.delay / 5) * 5, g ? g === 1 ? T("gaps1") : T("gapsn", g) : T("gaps0")));
    } else txt($("#health"), "");
  } catch (e) {
    $("#live").className = "pill need"; txt($("#live"), T("Not running")); delete $("#live").dataset.k;
    $("#tb-live").className = "tb-chip need"; $("#tb-live-t").textContent = T("Not running");
    if (!(S && S.update && S.update.step === "go")) { $("#say").className = "say easy need"; txt($("#say"), T("say_off")); }
  }
  setTimeout(tick, 60);
}

// ------------------------------------------------------------------ wiring
function wire() {
  for (const k of Object.keys(SLIDERS)) {
    const el = $("#" + k);
    el.addEventListener("input", e => {
      $("#o_" + k).textContent = SLIDERS[k](+e.target.value);
      fillRange(el);
      if (undo && k in undo) keepUndo(null);
      set(k, +e.target.value);
    });
    el.addEventListener("dblclick", () => {             // double-click = back to the default
      if (!S) return;
      el.value = S.defaults[k];
      el.dispatchEvent(new Event("input"));
    });
  }
  $("#studio").onclick = () => { if (S) replaceAll(S.studio); };
  $("#q_reset").onclick = () => { if (S) replaceAll(Object.fromEntries(["gate", "silence", "compressor", "deess", "warmth"].map(k => [k, S.defaults[k]]))); };
  $("#undo_go").onclick = () => { const u = undo; keepUndo(null); if (u) for (const [k, v] of Object.entries(u)) set(k, v); };
  $("#undo_x").onclick = () => keepUndo(null);
  for (const k of ["clean_on", "low_cut", "auto_level", "monitor", "silence", "wide"]) $("#" + k).onchange = e => set(k, e.target.checked);
  $("#mic").onchange = $("#mic2").onchange = e => set("mic", e.target.value);
  $("#view").onclick = e => { view(!simple); try { localStorage.setItem("mode", simple ? "simple" : "advanced"); } catch (x) {} e.currentTarget.blur(); window.scrollTo(0, 0); };
  $("#monitor_device").onchange = e => set("monitor_device", e.target.value);
  $("#mute").onclick = () => set("mute", !(S && S.settings.mute));
  $("#tone_reset").onclick = () => replaceAll({ tone: "natural", bass: 0, clarity: 0, air: 0, low_cut: true });
  $("#wide_reset").onclick = () => { if (S) replaceAll(Object.fromEntries(["wide_width", "wide_place", "wide_move"].map(k => [k, S.defaults[k]]))); };
  $("#pitch_reset").onclick = () => set("pitch", 0);
  $("#autostart").onchange = async e => { S = await api("/api/autostart", { on: e.target.checked }); draw(S); };
  $("#getcable").onclick = () => api("/api/get_cable", {});
  $$("#rescan, .rescan2").forEach(b => b.onclick = async () => { b.disabled = true; try { S = await api("/api/rescan", {}); draw(S); } catch (e) {} b.disabled = false; });
  $("#soundset").onclick = () => api("/api/open_sound_settings", {});
  $("#upd_get").onclick = async () => { S = await api("/api/update", { open: true }); draw(S); };
  $("#upd_later").onclick = async () => { S = await api("/api/update", { later: true }); draw(S); };
  $("#updates_on").onchange = async e => { S = await api("/api/update", { on: e.target.checked }); draw(S); };
  $("#upd_now").onclick = () => post("/api/update", { now: true });
  $("#upd_auto").onchange = $("#updates_auto").onchange = e => post("/api/update", { auto: e.target.checked });
  $("#pc_on").onchange = e => post("/api/pcsound", { on: e.target.checked });
  $("#pcon_x").onclick = () => post("/api/pcsound", { on: false });
  $("#quit").onclick = async () => { await api("/api/quit", {}); if (HOST) host("exit"); else window.close(); };
  $("#lang").onclick = () => { LANG = LANG === "ar" ? "en" : "ar"; set("lang", LANG); translate(); };
  $("#tb-lang").onclick = () => $("#lang").click();
  wireSounds(); wireCheck(); wireKey();
  nativeWindow();
  document.addEventListener("keydown", e => { if (e.ctrlKey && !e.altKey && !listening && (e.key.toLowerCase() === "m" || e.code === "KeyM")) { e.preventDefault(); $("#mute").click(); } });
}

// ------------------------------------------------------------------ inside MicLab.exe: its own title bar
const HOST = window.chrome && window.chrome.webview;
const host = m => { try { HOST && HOST.postMessage(m); } catch (e) {} };
function nativeWindow() {
  if (!HOST) return;
  document.body.classList.add("native");
  HOST.addEventListener("message", e => {
    const d = String(e.data || "");
    if (!d.startsWith("state:")) return;
    const [pin, act] = d.slice(6).split(",").map(Number);
    document.body.classList.toggle("inactive", !act);
    $("#tb-pin").classList.toggle("on", !!pin);
    $("#tb-pin").title = pin ? "Stop keeping on top" : "Keep on top";
  });
  $("#tb-min").onclick = () => host("min");
  $("#tb-close").onclick = () => host("close");
  $("#tb-pin").onclick = () => host("pin");
  // dragging, where the WebView2 runtime can't do it from the CSS app-region itself
  $("#tbar").addEventListener("mousedown", e => { if (e.button === 0 && !e.target.closest("button") && e.detail === 1) host("drag"); });
  // a mouse click leaves no frame around the button (Tab still shows where you are)
  $("#tbar").addEventListener("click", e => { const b = e.target.closest("button"); if (b && e.detail) b.blur(); });
  host("hello");
}

(async function start() {
  wire();
  S = await api("/api/state");
  LANG = S.settings.lang === "ar" ? "ar" : "en";
  firstView();
  translate();
  draw(S);
  tick();
  setInterval(async () => { try { S = await api("/api/state"); draw(S); } catch (e) {} }, 4000);
})();
