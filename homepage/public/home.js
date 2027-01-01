const series = [
  [
    42, 38, 49, 43, 41, 53, 40, 52, 47, 61, 126, 293, 486, 361, 215, 96, 65, 51,
    48, 44, 46,
  ],
  [0, 0, 0, 0, 0, 1, 0, 0, 0, 1, 4, 9, 12, 10, 4, 1, 0, 0, 0, 0, 0],
  [
    261, 250, 270, 278, 266, 293, 271, 263, 268, 295, 271, 273, 304, 289, 287,
    301, 266, 270, 258, 283, 269,
  ],
];
const notes = [
  [
    "평균 쿼리 시간이 42 ms에서 486 ms로 늘었어요.",
    "Mean query time rose from 42 ms to 486 ms.",
  ],
  [
    "잠금을 기다리는 세션이 12개까지 늘었어요.",
    "12 sessions were waiting for locks.",
  ],
  [
    "분당 호출 수는 261회에서 304회로 늘었어요.",
    "Calls per minute rose from 261 to 304.",
  ],
];
const el = (id) => document.getElementById(id);
const buttons = [...document.querySelectorAll(".switch button")];
let selected = 0,
  english = false;
function show(i) {
  selected = i;
  buttons.forEach((button, j) =>
    button.setAttribute("aria-pressed", String(j === i)),
  );
  const data = series[i],
    peak = Math.max(...data);
  const line =
    "M" +
    data.map((v, j) => 22 * j + "," + (140 - (125 * v) / peak)).join(" L");
  el("area").setAttribute("d", line + " V140 H0 Z");
  el("trace").setAttribute("d", line);
  el("peak").textContent = peak;
  el("unit").textContent = [
    "ms",
    english ? "sessions" : "세션",
    english ? "calls/min" : "회/분",
  ][i];
  el("insight").textContent = notes[i][Number(english)];
}
buttons.forEach((button, i) => (button.onclick = () => show(i)));
el("lang").onclick = () => {
  english = !english;
  document.documentElement.lang = english ? "en" : "ko";
  el("lang").lang = english ? "ko" : "en";
  el("lang").textContent = english ? "한국어" : "English";
  document.querySelectorAll("[data-en]").forEach((node) => {
    node.dataset.ko ??= node.textContent;
    node.textContent = english ? node.dataset.en : node.dataset.ko;
  });
  show(selected);
};
show(0);
