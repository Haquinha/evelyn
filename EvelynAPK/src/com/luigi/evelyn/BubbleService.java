package com.luigi.evelyn;

import android.app.*;
import android.os.*;
import android.content.*;
import android.graphics.*;
import android.graphics.drawable.*;
import android.view.*;
import android.widget.*;
import android.provider.Settings;

public class BubbleService extends Service {
    private WindowManager wm;
    private View bubble;
    private WindowManager.LayoutParams params;

    @Override
    public void onCreate() {
        super.onCreate();
        criarNotificacao();
        mostrarBolinha();
    }

    private void criarNotificacao() {
        String channel = "evelyn_companion";

        if (Build.VERSION.SDK_INT >= 26) {
            NotificationChannel ch = new NotificationChannel(
                channel, "Evelyn Companion",
                NotificationManager.IMPORTANCE_LOW
            );
            getSystemService(NotificationManager.class)
                .createNotificationChannel(ch);
        }

        Notification notification = new Notification.Builder(this, channel)
            .setContentTitle("Evelyn está por aqui")
            .setContentText("Companheira flutuante ativa")
            .setSmallIcon(android.R.drawable.ic_dialog_info)
            .build();

        startForeground(1, notification);
    }

    private void mostrarBolinha() {
        if (!Settings.canDrawOverlays(this)) return;

        wm = (WindowManager) getSystemService(WINDOW_SERVICE);

        ImageView image = new ImageView(this);
        image.setImageResource(R.drawable.evelyn);
        image.setScaleType(ImageView.ScaleType.CENTER_CROP);

        GradientDrawable shape = new GradientDrawable();
        shape.setShape(GradientDrawable.OVAL);
        image.setBackground(shape);
        image.setClipToOutline(true);

        int size = (int)(64 * getResources().getDisplayMetrics().density);

        params = new WindowManager.LayoutParams(
            size, size,
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE,
            PixelFormat.TRANSLUCENT
        );

        params.gravity = Gravity.TOP | Gravity.LEFT;
        params.x = 30;
        params.y = 200;

        image.setOnTouchListener(new BubbleTouchListener(this));

        bubble = image;
        wm.addView(bubble, params);
    }

    private static class BubbleTouchListener implements View.OnTouchListener {
        private final BubbleService service;
        private float startX, startY;
        private int initialX, initialY;
        private boolean moved;

        BubbleTouchListener(BubbleService service) {
            this.service = service;
        }

        @Override
        public boolean onTouch(View v, MotionEvent event) {
            switch (event.getAction()) {
                case MotionEvent.ACTION_DOWN:
                    android.util.Log.d("EVELYN", "ACTION_DOWN DETECTADO");
                    startX = event.getRawX();
                    startY = event.getRawY();
                    initialX = service.params.x;
                    initialY = service.params.y;
                    moved = false;
                    return true;

                case MotionEvent.ACTION_MOVE:
                    float dx = event.getRawX() - startX;
                    float dy = event.getRawY() - startY;

                    if (Math.abs(dx) > 8 || Math.abs(dy) > 8)
                        moved = true;

                    service.params.x = initialX + (int) dx;
                    service.params.y = initialY + (int) dy;
                    service.wm.updateViewLayout(service.bubble, service.params);
                    return true;

                case MotionEvent.ACTION_UP:
                    if (!moved) { android.util.Log.d("EVELYN", "TOQUE DETECTADO");
                        Toast.makeText(
                            service,
                            "E aí, mortalhada! Eu sou a Evelyn.",
                            Toast.LENGTH_SHORT
                        ).show();
                    }
                    return true;
            }
            return false;
        }
    }

    @Override
    public void onDestroy() {
        if (wm != null && bubble != null) {
            wm.removeView(bubble);
        }
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
