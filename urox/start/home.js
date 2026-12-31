const clock = document.querySelector("time");
const date = document.querySelector("#date");
const hours = new Intl.DateTimeFormat(undefined, {
  hour: "2-digit", minute: "2-digit", hourCycle: "h23",
});
const day = new Intl.DateTimeFormat(undefined, {
  weekday: "long", day: "numeric", month: "long",
});
let timer;

function tick() {
  clearTimeout(timer);
  if (document.hidden) {
    return;
  }
  const now = new Date();
  clock.textContent = hours.format(now);
  date.textContent = day.format(now);
  timer = setTimeout(tick, 60000 - (now.getTime() % 60000));
}

document.addEventListener("visibilitychange", tick);
tick();
