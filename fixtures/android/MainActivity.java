package com.aegis.fixture;
import android.app.Activity;
import android.os.Bundle;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
public class MainActivity extends Activity {
    private int count=0;
    @Override public void onCreate(Bundle state){
        super.onCreate(state);
        LinearLayout l=new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);
        l.setPadding(40,100,40,40);
        TextView text=new TextView(this);
        text.setText("AEGIS fixture: 0");
        text.setTextSize(24);
        Button b=new Button(this);
        b.setText("Increment");
        b.setId(R.id.increment);
        b.setOnClickListener(v->{count++;text.setText("AEGIS fixture: "+count);});
        l.addView(text);l.addView(b);setContentView(l);
    }
}
