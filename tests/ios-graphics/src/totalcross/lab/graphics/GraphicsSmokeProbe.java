// SPDX-License-Identifier: MIT
package totalcross.lab.graphics;

import totalcross.io.File;
import totalcross.json.JSONObject;
import totalcross.sys.Convert;
import totalcross.sys.Settings;
import totalcross.sys.Vm;
import totalcross.ui.Button;
import totalcross.ui.Control;
import totalcross.ui.Edit;
import totalcross.ui.Label;
import totalcross.ui.MainWindow;
import totalcross.ui.event.ControlEvent;
import totalcross.ui.event.Event;
import totalcross.ui.gfx.Color;
import totalcross.ui.gfx.Graphics;

/** Scene lifecycle checkpoints plus independently observable frame transitions. */
public final class GraphicsSmokeProbe extends MainWindow {
  private static final String REPORT_NAME = "tc-ios-graphics-report.log";
  private final StringBuffer report = new StringBuffer();
  private Label status;
  private Edit edit;
  private Button button;
  private PrimitivePanel panel;
  private boolean changed;
  private static int starts;
  private int down, up, taps;
  private final int session = Vm.getTimeStamp();

  public void initUI() {
    starts++;
    setBackColor(Color.WHITE);
    status = new Label("TC Scene");
    edit = new Edit();
    button = new Button("CHANGE COLORS");
    panel = new PrimitivePanel(this);
    add(status);
    add(panel);
    add(edit);
    add(button);
    layoutProbe();
    checkpoint("startup");
  }

  private void layoutProbe() {
    int x = width / 10, w = width - x * 2, h = height / 10;
    status.setRect(x, h, w, h);
    edit.setRect(x, 2*h, w, h);
    button.setRect(x, 3*h, w, h);
    panel.setRect(x, 5*h, w, 3*h);
  }

  public void reposition() {
    super.reposition();
    if (button != null && panel != null) layoutProbe();
  }

  public void onMinimize() { down++; checkpoint("min"); }
  public void onRestore() { up++; checkpoint("restore"); }

  private void checkpoint(String stage) {
    emit(stage, "PASS", session + "," + starts + "," + down + "," + up + ","
        + taps + "," + width + "," + height + "," + (edit == null ? "" : edit.getText()));
  }

  public void onEvent(Event event) {
    if (event.type == ControlEvent.PRESSED && event.target == button && button != null) {
      setSIP(SIP_HIDE, null, false);
      taps++;
      changed = !changed;
      status.setText("TC " + starts + "   MIN " + down + "   RESTORE " + up + "   TAP " + taps);
      checkpoint("tap");
      repaintNow();
    }
  }

  private void emit(String stage, String statusText, String detail) {
    try {
      JSONObject record = new JSONObject();
      record.put("stage", stage);
      record.put("status", statusText);
      record.put("detail", detail);
      String line = "TC_GRAPHICS_JSON " + record.toString();
      Vm.debug(line);
      report.append(line).append('\n');
      // Small, discrete checkpoint write; not in every paint frame.
      String path = Convert.appendPath(Settings.appPath, REPORT_NAME);
      byte[] bytes = report.toString().getBytes();
      try (File file = new File(path, File.CREATE_EMPTY)) {
        int n = file.writeBytes(bytes, 0, bytes.length);
        if (n != bytes.length) {
          Vm.debug("TC_GRAPHICS_PERSIST_FAILED short-write=" + n);
        }
        file.flush();
      }
    } catch (Throwable failure) {
      Vm.debug("TC_GRAPHICS_PERSIST_FAILED " + failure);
    }
  }

  private static final class PrimitivePanel extends Control {
    private final GraphicsSmokeProbe owner;

    PrimitivePanel(GraphicsSmokeProbe owner) {
      this.owner = owner;
    }

    @Override
    public void onPaint(Graphics g) {
      int w = Math.max(1, width);
      int h = Math.max(1, height);
      int[] palette = owner.changed
          ? new int[] {Color.CYAN, Color.MAGENTA, Color.ORANGE, Color.getRGB(132, 60, 220)}
          : new int[] {Color.RED, Color.GREEN, Color.BLUE, Color.YELLOW};
      g.backColor = Color.WHITE;
      g.fillRect(0, 0, w, h);
      // Four broad, saturated panels are easy to identify in an iPhone PNG.
      for (int i = 0; i < 4; i++) {
        int x0 = i * w / 4;
        int x1 = (i + 1) * w / 4;
        g.backColor = palette[i];
        g.fillRect(x0, 0, x1 - x0, h);
      }
      g.foreColor = Color.BLACK;
      g.drawRect(0, 0, w - 1, h - 1);
      g.drawLine(0, 0, w - 1, h - 1);
      g.drawLine(0, h - 1, w - 1, 0);
      g.backColor = Color.WHITE;
      g.fillCircle(w / 2, h / 2, Math.max(6, Math.min(w, h) / 6));
      g.foreColor = Color.BLACK;
      g.drawCircle(w / 2, h / 2, Math.max(6, Math.min(w, h) / 6));
      g.drawText("Skia: line / rect / circle", Math.max(6, w / 30), Math.max(14, h / 9));

    }
  }
}
