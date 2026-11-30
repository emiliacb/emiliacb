// Going back closes a sheet: on Android, ui-sdk listens for it with a
// CloseWatcher. But the request goes to the document that has the focus, and
// once an embedded frame (Cal.com's calendar) has been touched, that is the
// frame, which has nothing to close, so the browser left the page instead.
//
// guardBack(drawer), called as a drawer opens, puts an entry of its own in
// the history (same URL), so that a back press takes it and closes the
// drawer, wherever the focus is. The entries the frame adds on top of it
// (Cal.com does when a time is picked) are gone back through first, as the
// frame has them.
//
// Closed any other way (the X, Escape, outside, a swipe, or the CloseWatcher
// when the focus is on the page), it goes back past every entry it and the
// frame added, one step at a time until the history is where it was before
// it opened, so that no back press is left that does nothing. Each opening
// marks its entries, so an older one is never taken for the current one.
const KEY = "sidebar";
// A step through the frame's own entries fires no popstate on the page;
// waited for this long instead.
const STEP_MS = 400;
// No sheet adds more than this; a bound, should the history be odd.
const MAX_STEPS = 50;
const watched = new WeakSet();
let guarded = null;
let mark = 0;
let unwinding = false;

const ours = (drawer) => Boolean(history.state && history.state[KEY] === drawer.id);
const current = (drawer) => ours(drawer) && history.state.mark === mark;

function step() {
  return new Promise(function (resolve) {
    const done = function () {
      window.removeEventListener("popstate", done);
      clearTimeout(timer);
      resolve();
    };
    const timer = setTimeout(done, STEP_MS);
    window.addEventListener("popstate", done);
    history.back();
  });
}

// Back while the entry is one of the drawer's: the entry before the first is
// the page's own, on the same document, so this never leaves the page.
// One step at a time, each waiting for the last, so in turn and not a loop.
function unwind(drawer, left = MAX_STEPS) {
  if (left === 0 || !ours(drawer)) {
    unwinding = false;
    return Promise.resolve();
  }
  unwinding = true;
  return step().then(() => unwind(drawer, left - 1));
}

window.addEventListener("popstate", function () {
  const drawer = guarded;
  if (unwinding || !drawer || current(drawer)) return;
  guarded = null;
  if (drawer.open) drawer.open = false;
  // Landed on an older opening's entry: past those too.
  if (ours(drawer)) unwind(drawer);
});

function watch(drawer) {
  if (watched.has(drawer)) return;
  watched.add(drawer);
  drawer.addEventListener("openchangecomplete", function () {
    if (drawer.open || guarded !== drawer) return;
    guarded = null;
    unwind(drawer);
  });
}

export function guardBack(drawer) {
  watch(drawer);
  if (guarded === drawer) return;
  guarded = drawer;
  mark += 1;
  history.pushState({ [KEY]: drawer.id, mark }, "");
}
