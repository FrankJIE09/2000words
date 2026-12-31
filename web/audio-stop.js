export function bindShiftStop(stopFn) {
  let shiftAlone = false;
  document.addEventListener("keydown", (e) => {
    if (e.key === "Shift") {
      if (!e.repeat) shiftAlone = true;
      return;
    }
    shiftAlone = false;
  });
  document.addEventListener("keyup", (e) => {
    if (e.key !== "Shift") return;
    const alone = shiftAlone;
    shiftAlone = false;
    if (!alone) return;
    e.preventDefault();
    stopFn();
  });
}
