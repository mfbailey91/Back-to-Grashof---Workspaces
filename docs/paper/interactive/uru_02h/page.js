"use strict";

(() => {
  const {UruAnalysis, UruGraphics, UruPointReceipts, Uru02hModel: row} = window;
  const form = document.querySelector("#tip-form");
  const verdict = document.querySelector("#verdict");
  const download = document.querySelector("#download");
  const canvas = document.querySelector("#robot");
  const poseLabel = document.querySelector("#pose");
  const lengths = row.physical.abc.map(value => UruAnalysis.number(UruAnalysis.exact(value)));
  const reference = [0, -70, 125, 0, -55, 0];
  let packet = null;

  function text(tag, value) {
    const node = document.createElement(tag);
    node.textContent = value;
    return node;
  }

  function draw(pose) {
    const position = UruGraphics.fk(lengths, pose || reference);
    UruGraphics.draw(canvas, UruGraphics.schematic(position.pivots), {
      center: [0, 0, 0], span: 2.35, plane: "orbit", angle: 30, quarter: false, query: null,
      transient: true,
    });
    canvas.dataset.pose = pose ? "witness" : "reference";
    poseLabel.textContent = pose
      ? "Witness joint angles (degrees) · " + pose.map(value => value.toFixed(6)).join(", ")
      : "Reference pose";
  }

  const stops = document.querySelector("#stops");
  for (let i = 0; i < row.physical.axes.length; i++) {
    const interval = row.physical.stops_deg[i].join(", ");
    const tr = document.createElement("tr");
    tr.append(text("th", "J" + (i + 1)), text("td", row.physical.axes[i]), text("td", "[" + interval + "]"));
    stops.append(tr);
  }

  function check() {
    packet = null;
    download.disabled = true;
    delete verdict.dataset.reach;
    delete verdict.dataset.full;
    try {
      packet = UruPointReceipts.inspect(row, [...new FormData(form).values()]);
      verdict.dataset.reach = packet.reach;
      verdict.dataset.full = packet.full_pointing;
      verdict.replaceChildren(
        text("strong", "Reach " + packet.reach + " · Full pointing " + packet.full_pointing),
        text("p", "Exact input (" + packet.tip.join(", ") + ")"),
        text("p", packet.position_witness ? "Pose recorded for independent FK readback." : "Position witness unavailable."),
      );
      if (packet.status === "INCOMPLETE") verdict.append(text("p", "Receipt incomplete."));
      draw(packet.position_witness?.q_deg);
      download.disabled = false;
    } catch (error) {
      verdict.replaceChildren(text("strong", "Inspection unavailable"), text("p", error.message));
      draw(null);
    }
  }

  form.addEventListener("submit", event => {
    event.preventDefault();
    check();
  });
  form.addEventListener("input", () => {
    packet = null;
    download.disabled = true;
    delete verdict.dataset.reach;
    delete verdict.dataset.full;
    verdict.replaceChildren(text("p", "Check the edited coordinates to get new evidence."));
    draw(null);
  });
  download.addEventListener("click", () => {
    if (!packet) return;
    const url = URL.createObjectURL(new Blob([JSON.stringify(packet, null, 2) + "\n"], {type: "application/json"}));
    const link = document.createElement("a");
    link.href = url;
    link.download = "uru-02h-point.json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });
  check();
})();
