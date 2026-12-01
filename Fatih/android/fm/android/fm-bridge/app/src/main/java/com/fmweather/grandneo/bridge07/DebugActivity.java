package com.fmweather.grandneo.bridge07;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.DialogInterface;
import android.content.Intent;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.StateListDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.SystemClock;
import android.provider.Settings;
import android.text.Editable;
import android.text.InputType;
import android.text.TextUtils;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;
import java.math.BigDecimal;
import java.util.Locale;
import java.util.UUID;
import org.json.JSONArray;
import org.json.JSONObject;

/** Optional API17 screen. All live fields reserve their space, including unknown/busy states. */
public final class DebugActivity extends Activity {
    private static final int BG=0xff0b1326,CARD=0xff17223b,INK=0xffeff4ff,MUTED=0xffa6b5ce,GREEN=0xff62e4b5,ORANGE=0xffffc078;
    private final Handler handler=new Handler();
    private final FrequencyInput input=new FrequencyInput();
    private final VolumeControl level=new VolumeControl();
    private EditText frequency;
    private TextView frequencyValue,inputInfo,live,metrics,radioState,ps,rt,rdsInfo,psAge,rtAge,audioInfo,volumeValue,protection,diagnostics,result,audioResult;
    private Button quieter,louder,recordButton;
    private String promptedRecording,saveRequest;
    private long saveSentAt;
    private AlertDialog namingDialog;
    private TextView digitalInfo,rdsExtra;
    private String attachedSession,userRequest,userAction,pendingTune,volumeRequest,audioRequest,audioAction,announcedRequest;
    private long userSentAt,tuneSentAt,volumeSentAt,audioSentAt,lastBootAt=-1,lastVolumeReadingAt=-1,lastKeyStepAt=-1;
    private int seq;
    private boolean visible,writingFrequency,liveVolumeKnown;
    private JSONObject latest;
    private Toast toast;

    private final Runnable refresh=new Runnable(){public void run(){
        if(!visible)return;
        try {
            JSONObject snapshot=FmService.uiSnapshot();
            if(snapshot!=null) {
                String session=snapshot.optString("session_id");
                if(!session.equals(attachedSession)){attachedSession=session;FmService.uiVisible(true);}
            } else if(lastBootAt<0 || SystemClock.elapsedRealtime()-lastBootAt>=5000) {
                lastBootAt=SystemClock.elapsedRealtime();send("status",null,false);
            }
            render(snapshot);
        } catch(RuntimeException e) {
            android.util.Log.e("FMWeatherUI","Live render failed",e);
            clearLive("Durum okunamadı");commandError(e);
        }
        handler.postDelayed(this,500);
    }};
    private final Runnable sendVolume=new Runnable(){public void run(){
        if(!visible || volumeRequest!=null)return;
        long target=level.takeRequest();
        if(target<0)return;
        try {
            volumeRequest=send("volume",Long.valueOf(target),true);
            volumeSentAt=SystemClock.elapsedRealtime();
        } catch(RuntimeException e) {level.complete(false);volumeRequest=null;commandError(e);}
        renderVolume(SystemClock.elapsedRealtime());
    }};

    @Override public void onCreate(Bundle saved){
        super.onCreate(saved);
        if(saved!=null)seq=saved.getInt("seq");
        ScrollView scroll=new ScrollView(this);scroll.setTag("page_scroll");scroll.setFillViewport(true);scroll.setBackgroundColor(BG);
        LinearLayout page=column();page.setFocusableInTouchMode(true);page.setPadding(dp(12),dp(16),dp(12),dp(24));scroll.addView(page);
        LinearLayout header=row();ImageView icon=new ImageView(this);icon.setImageResource(R.drawable.ic_launcher);
        header.addView(icon,new LinearLayout.LayoutParams(dp(52),dp(52)));
        LinearLayout words=column();words.setPadding(dp(10),0,0,0);
        text(words,"FM WEATHER",12,GREEN,1,"title");text(words,"0.7r8 · Canlı radyo",21,INK,1,"version");
        header.addView(words,new LinearLayout.LayoutParams(0,-2,1));page.addView(header);
        live=text(page,"Güncel durum okunuyor…",12,ORANGE,1,"live");live.setPadding(0,dp(10),0,dp(6));
        result=text(page,"Son ekran komutu: henüz yok",12,MUTED,2,"command_result");

        LinearLayout radio=card(page,"ALICIDAN OKUNAN DURUM");
        frequencyValue=text(radio,"— MHz",36,INK,1,"frequency_value");frequencyValue.setTypeface(Typeface.DEFAULT,Typeface.BOLD);
        radioState=text(radio,"Güncel FM durumu bekleniyor",13,ORANGE,1,"radio_state");
        metrics=text(radio,"RSSI —     SNR —",17,INK,1,"metrics");metrics.setPadding(0,dp(8),0,dp(6));
        LinearLayout power=row();button(power,"FM aç","start",GREEN);button(power,"FM kapat","stop",ORANGE);radio.addView(power);
        text(radio,"FREKANS · MHz",11,MUTED,1,"frequency_label").setPadding(0,dp(12),0,0);
        LinearLayout tuning=row();frequency=new EditText(this);frequency.setTag("frequency_input");
        frequency.setSingleLine(true);frequency.setTextColor(INK);frequency.setTextSize(20);frequency.setLongClickable(false);
        frequency.setInputType(InputType.TYPE_CLASS_NUMBER|InputType.TYPE_NUMBER_FLAG_DECIMAL);
        frequency.setHint("MHz");frequency.setHintTextColor(MUTED);
        tuning.addView(frequency,new LinearLayout.LayoutParams(0,dp(48),1));
        Button apply=button(tuning,"Uygula","tune",GREEN);
        LinearLayout.LayoutParams applySize=new LinearLayout.LayoutParams(dp(88),dp(48));applySize.setMargins(dp(4),dp(6),0,0);apply.setLayoutParams(applySize);
        radio.addView(tuning);inputInfo=text(radio,"Güncel frekans bekleniyor.",11,MUTED,1,"input_info");
        frequency.addTextChangedListener(new TextWatcher(){
            public void beforeTextChanged(CharSequence s,int start,int count,int after){}
            public void onTextChanged(CharSequence s,int start,int before,int count){
                if(!writingFrequency){input.edited();put(inputInfo,"Yazılan hedef · henüz uygulanmadı");inputInfo.setTextColor(ORANGE);}
            }
            public void afterTextChanged(Editable e){}
        });

        LinearLayout rds=card(page,"RDS · CANLI İÇERİK");
        rdsInfo=text(rds,"RDS durumu bilinmiyor",17,ORANGE,1,"rds_state");
        text(rds,"PS · son alınan",11,MUTED,1,"ps_label").setPadding(0,dp(8),0,0);
        ps=text(rds,"Güncel PS yok",22,INK,1,"ps");ps.setTypeface(Typeface.MONOSPACE);
        psAge=text(rds,"PS yaşı: —",11,MUTED,1,"ps_age");psAge.setTypeface(Typeface.MONOSPACE);
        text(rds,"RT · son alınan",11,MUTED,1,"rt_label").setPadding(0,dp(8),0,0);
        rt=text(rds,"Güncel RT yok",15,INK,3,"rt");
        rtAge=text(rds,"RT yaşı: —",11,MUTED,1,"rt_age");rtAge.setTypeface(Typeface.MONOSPACE);
        rdsExtra=text(rds,"RDS ayrıntıları: —",12,MUTED,12,"rds_extra");
        LinearLayout rdsButtons=row();button(rdsButtons,"RDS aç","rds_on",GREEN);button(rdsButtons,"RDS kapat","rds_off",ORANGE);rds.addView(rdsButtons);

        LinearLayout audio=card(page,"SES ÇIKIŞI");
        audioInfo=text(audio,"Güncel çıkış seçimi bekleniyor",13,MUTED,1,"audio_route");
        LinearLayout routes=row();button(routes,"Telefon (zorunlu)","audio_speaker",GREEN);button(routes,"Kablolu kulaklık","audio_headset",GREEN);audio.addView(routes);
        recordButton=button(audio,"WAV kaydı başlat","record_toggle",GREEN);
        LinearLayout digitalRoutes=row();button(digitalRoutes,"PCM başlat","audio_stream_start",GREEN);button(digitalRoutes,"Dijital durdur","audio_digital_stop",ORANGE);audio.addView(digitalRoutes);
        text(audio,"Anten için kulaklık takılı kalsın.\nÇıkış seçimini sesi dinleyerek doğrula.",11,MUTED,2,"audio_hint").setPadding(0,dp(6),0,0);
        LinearLayout volumeRow=row();
        quieter=button(volumeRow,"Ses −","quieter",GREEN);
        volumeValue=text(volumeRow,"— / —\nFM ses seviyesi",16,INK,2,"volume_value");volumeValue.setGravity(Gravity.CENTER);
        volumeValue.setTypeface(Typeface.MONOSPACE);volumeValue.setLayoutParams(new LinearLayout.LayoutParams(0,dp(62),1));
        louder=button(volumeRow,"Ses +","louder",GREEN);
        for(Button b:new Button[]{quieter,louder}){
            LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(dp(72),dp(48));p.setMargins(dp(2),dp(6),dp(2),0);b.setLayoutParams(p);
        }
        audio.addView(volumeRow);
        text(audio,"Telefonun ses tuşları da FM sesini ayarlar.",11,MUTED,1,"volume_hint");
        digitalInfo=text(audio,"Dijital ses: —",12,MUTED,3,"digital_audio");
        audioResult=text(audio,"Son ses komutu: henüz yok",12,MUTED,3,"audio_result");

        LinearLayout guard=card(page,"SERVİS");
        protection=text(guard,"Güncel servis bilgisi bekleniyor",12,INK,2,"protection");
        diagnostics=text(guard,"Kuyruk — · Taşma —\nCallback kaybı —",12,MUTED,2,"diagnostics");
        text(guard,"Ekrandan çıkmak FM servisini durdurmaz.",11,MUTED,1,"service_hint");
        button(guard,"Şimdi yenile","status",GREEN);
        button(guard,"Teşhis ve geçmiş","diagnostics",GREEN);
        button(guard,"Uygulama ayarları","settings",MUTED);
        setContentView(scroll);page.requestFocus();clearLive("Güncel durum okunuyor");
    }

    @Override protected void onResume(){
        super.onResume();attachedSession=null;lastBootAt=-1;visible=true;handler.removeCallbacks(refresh);handler.post(refresh);
    }
    @Override protected void onPause(){
        visible=false;if(namingDialog!=null){namingDialog.dismiss();namingDialog=null;}promptedRecording=null;handler.removeCallbacks(refresh);handler.removeCallbacks(sendVolume);
        level.cancel();level.observe(-1,-1,false);volumeRequest=null;lastVolumeReadingAt=-1;
        FmService.uiVisible(false);super.onPause();
    }
    @Override protected void onSaveInstanceState(Bundle out){super.onSaveInstanceState(out);out.putInt("seq",seq);}
    @Override public boolean dispatchKeyEvent(KeyEvent event){
        int key=event.getKeyCode();
        if(visible && (key==KeyEvent.KEYCODE_VOLUME_UP || key==KeyEvent.KEYCODE_VOLUME_DOWN)){
            if(event.getAction()==KeyEvent.ACTION_DOWN){
                long now=SystemClock.elapsedRealtime();
                if(event.getRepeatCount()==0 || lastKeyStepAt<0 || now-lastKeyStepAt>=180){
                    lastKeyStepAt=now;stepVolume(key==KeyEvent.KEYCODE_VOLUME_UP?1:-1);
                }
            }
            return true;
        }
        return super.dispatchKeyEvent(event);
    }
    private void click(String action){
        try {
            if("record_toggle".equals(action)){
                JSONObject da=latest==null?null:latest.optJSONObject("digital_audio");
                if(da==null){notice("Önce FM servisini başlat.");return;}
                JSONObject pending=da.optJSONObject("recording_pending");
                if(pending!=null){promptedRecording=null;askName(pending);return;}
                boolean active="record".equals(da.optString("mode"))&&("RUNNING".equals(da.optString("state"))||"STARTING".equals(da.optString("state"))||"STALLED".equals(da.optString("state")));
                send(active?"audio_record_stop":"audio_record_start",null,true);return;
            }
            if("quieter".equals(action)){stepVolume(-1);return;}
            if("louder".equals(action)){stepVolume(1);return;}
            if("diagnostics".equals(action)){showDiagnostics();return;}
            if("settings".equals(action)){
                startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,Uri.parse("package:"+getPackageName())));return;
            }
            send(action,null,true);
        } catch(RuntimeException e){commandError(e);}
    }
    private void stepVolume(int delta){
        long now=SystemClock.elapsedRealtime();
        if(!level.available() || lastVolumeReadingAt<0 || now-lastVolumeReadingAt>LiveReading.STATUS_MAX_AGE_MS){
            notice("Önce güncel FM ses bilgisi bekleniyor.");return;
        }
        if(level.step(delta)){
            handler.removeCallbacks(sendVolume);handler.postDelayed(sendVolume,150);
            renderVolume(now);
        }
    }
    private String send(String action,Long argument,boolean fromUser){return send(action,argument,fromUser,null,null);}
    private String send(String action,Long argument,boolean fromUser,String recordingId,String filename){
        String id="ui_"+UUID.randomUUID().toString();if(seq==Integer.MAX_VALUE)seq=0;
        Intent intent=new Intent(this,FmService.class).putExtra("action",action).putExtra("request_id",id).putExtra("sequence",++seq);
        if("audio_record_save".equals(action)){intent.putExtra("recording_id",recordingId).putExtra("filename",filename);}
        if("tune".equals(action)){
            long khz=new BigDecimal(frequency.getText().toString().trim().replace(',','.')).multiply(new BigDecimal("1000")).longValueExact();
            if(khz<87500 || khz>108000 || khz%50!=0)throw new IllegalArgumentException("87,500–108,000 MHz; 0,050 MHz adımlar.");
            intent.putExtra("frequency_khz",khz);
        } else if("volume".equals(action))intent.putExtra("volume",argument.longValue());
        if(startService(intent)==null)throw new IllegalStateException("FM servisi başlatılamadı");
        long now=SystemClock.elapsedRealtime();
        if("tune".equals(action)){pendingTune=id;tuneSentAt=now;input.applied();}
        if("status".equals(action) && fromUser){input.discard();pendingTune=null;}
        if(fromUser){
            userRequest=id;userAction=action;userSentAt=now;announcedRequest=null;
            put(result,label(action)+" · Gönderildi\nServis sonucu bekleniyor.");result.setTextColor(ORANGE);
            if(isAudio(action)){
                audioRequest=id;audioAction=action;audioSentAt=now;
                put(audioResult,label(action)+" · Gönderildi\nServis sonucu bekleniyor.");audioResult.setTextColor(ORANGE);
            }
            if(!"volume".equals(action))notice(label(action)+" gönderildi.");
        }
        return id;
    }
    private static boolean isAudio(String action){return "volume".equals(action) || action.startsWith("audio_");}
    private static JSONObject response(JSONObject snapshot,String id){
        if(snapshot==null || id==null)return null;JSONArray replies=snapshot.optJSONArray("responses");
        if(replies!=null)for(int i=replies.length()-1;i>=0;i--){JSONObject r=replies.optJSONObject(i);if(r!=null && id.equals(r.optString("request_id")))return r;}
        return null;
    }
    private void setFrequency(String value){
        if(value.equals(frequency.getText().toString()))return;
        writingFrequency=true;
        try{frequency.setText(value);frequency.setSelection(value.length());}finally{writingFrequency=false;}
    }
    private static String rdsValue(JSONObject o,String key){return o==null || o.isNull(key)?"—":o.optString(key);}
    private static String rdsAge(JSONObject o,String key){long age=o==null?-1:o.optLong(key,-1);return age<0?"—":ageText(age)+(age>15000?" (eski)":"");}
    private void clearLive(String reason){
        liveVolumeKnown=false;
        put(live,reason);live.setTextColor(ORANGE);
        put(frequencyValue,"— MHz");put(radioState,"Güncel FM durumu bilinmiyor");radioState.setTextColor(ORANGE);
        put(metrics,"RSSI —     SNR —");put(rdsInfo,"RDS durumu bilinmiyor");rdsInfo.setTextColor(ORANGE);
        put(ps,"Güncel PS yok");put(rt,"Güncel RT yok");put(psAge,"PS yaşı: —");put(rtAge,"RT yaşı: —");
        put(rdsExtra,"RDS ayrıntıları: —");
        put(audioInfo,"Güncel çıkış seçimi bilinmiyor");
        put(digitalInfo,"Dijital ses: —");
        if(input.followsReceiver() && pendingTune==null){setFrequency("");put(inputInfo,"Güncel frekans bekleniyor.");inputInfo.setTextColor(MUTED);}
    }

    private void render(JSONObject snapshot){
        JSONObject da=snapshot==null?null:snapshot.optJSONObject("digital_audio");
        put(digitalInfo,da==null?"Dijital ses: —":"Dijital: "+da.optString("state")+" / "+da.optString("mode", "—")+"\nKayıp frame: "+da.optLong("dropped_frames")+(da.isNull("error")?"":" · "+da.optString("error")));
        latest=snapshot;long now=SystemClock.elapsedRealtime();
        JSONObject pending=da==null?null:da.optJSONObject("recording_pending");
        String state=da==null?"":da.optString("state");
        boolean recording=da!=null&&"record".equals(da.optString("mode"))&&("RUNNING".equals(state)||"STARTING".equals(state)||"STALLED".equals(state));
        recordButton.setText(pending!=null?"Kaydı adlandır":recording?"Kaydı durdur":"WAV kaydı başlat");
        if(saveRequest!=null){JSONObject reply=response(snapshot,saveRequest);if(reply!=null||pending==null||now-saveSentAt>12000){saveRequest=null;if(pending!=null&&(reply==null||!reply.optBoolean("ok"))){promptedRecording=null;notice("Dosya kaydetme doğrulanamadı. Durumu kontrol et.");}}}
        boolean recordCommandPending=audioAction!=null&&audioAction.startsWith("audio_record_")&&response(snapshot,audioRequest)==null&&now-audioSentAt<12000;
        recordButton.setEnabled(!recordCommandPending&&!(da!=null&&"STOPPING".equals(state)));
        if(da!=null&&!da.isNull("recording_store_error"))put(digitalInfo,digitalInfo.getText()+"\nKayıt depolama hatası: "+da.optString("recording_store_error"));
        if(pending!=null&&!recording&&saveRequest==null)askName(pending);
        if(snapshot==null){
            clearLive("Servis yanıtı bekleniyor");level.observe(-1,-1,false);lastVolumeReadingAt=-1;renderVolume(now);
            put(protection,"Servis bilgisi bekleniyor");put(diagnostics,"Kuyruk — · Taşma —\nCallback kaybı —");return;
        }
        if(volumeRequest!=null){
            JSONObject reply=response(snapshot,volumeRequest);
            if(reply!=null || now-volumeSentAt>12000){
                level.complete(reply!=null && reply.optBoolean("ok"));volumeRequest=null;
                if(reply==null)notice("Ses ayarı yanıtı alınamadı; teşhisi kontrol et.");
            }
        }
        if(response(snapshot,pendingTune)!=null || (pendingTune!=null && now-tuneSentAt>12000)){pendingTune=null;input.applied();}
        JSONObject fm=snapshot.optJSONObject("fm"),rds=snapshot.optJSONObject("rds"),service=snapshot.optJSONObject("service");
        String busy=snapshot.isNull("control_in_flight")?null:snapshot.optString("control_in_flight");
        long age=snapshot.optLong("status_age_ms",-1);
        RdsState.Snapshot content=rds==null?null:new RdsState.Snapshot(rds.optLong("frequency_khz"),nullable(rds,"ps"),nullable(rds,"rt"),
            fm!=null && "received".equals(fm.optString("rds_content_state")),rds.optLong("last_content_monotonic_ms",-1),rds.optBoolean("receiving"),
            rds.optLong("ps_observed_monotonic_ms",-1),rds.optLong("rt_observed_monotonic_ms",-1));
        LiveReading reading=new LiveReading(fm!=null && snapshot.isNull("status_error") && busy==null,age,
            fm!=null && fm.optBoolean("on"),fm!=null && fm.optBoolean("rds_enabled"),fm==null?0:fm.optLong("frequency_khz"),content,now);
        if(!reading.fresh){
            clearLive(busy==null?"Güncel yanıt yok · yenileme bekleniyor":"İşlem sürüyor · "+label(busy));
            if(busy==null){level.observe(-1,-1,false);lastVolumeReadingAt=-1;}
        } else {
            put(live,"CANLI · Ölçüm yaşı: "+ageText(age));live.setTextColor(GREEN);
            long khz=fm.optLong("frequency_khz");put(frequencyValue,FmService.frequencyText(khz));
            put(radioState,(reading.radioOn?"FM AÇIK":"FM KAPALI")+" · "+(fm.optBoolean("headset")?"Anten takılı":"Anten yok"));radioState.setTextColor(reading.radioOn?GREEN:MUTED);
            put(metrics,reading.radioOn?"RSSI "+fm.optLong("rssi_raw")+"    SNR "+fm.optLong("snr_raw"):"FM kapalı · ölçüm yok");
            if(input.followsReceiver() && pendingTune==null){setFrequency(FrequencyInput.mhz(khz));put(inputInfo,"Alıcıdan okunan frekans");inputInfo.setTextColor(MUTED);}
            else {put(inputInfo,pendingTune!=null?"Frekans komutu bekleniyor":"Yazılan hedef · henüz uygulanmadı");inputInfo.setTextColor(ORANGE);}
            String reception=fm.optString("rds_reception_state","UNKNOWN");
            String title="FM_OFF".equals(reception)?"FM KAPALI":"DISABLED".equals(reception)?"RDS KAPALI":"RECEIVING".equals(reception)?"RDS VERİ ALIYOR":"STALE".equals(reception)?"RDS VERİSİ ESKİ":"NOT_ARMED".equals(reception)?"RDS AÇIK · ALIM HAZIR DEĞİL":"RDS AÇIK · VERİ BEKLİYOR";
            put(rdsInfo,title);rdsInfo.setTextColor("RECEIVING".equals(reception)?GREEN:ORANGE);
            put(ps,content!=null && content.ps!=null?JSONObject.quote(content.ps):"PS alınmadı");
            put(rt,content!=null && content.rt!=null?content.rt:"RT alınmadı");
            put(psAge,"PS yaşı: "+rdsAge(rds,"ps_age_ms"));put(rtAge,"RT yaşı: "+rdsAge(rds,"rt_age_ms"));
            put(rdsExtra,"Son RDS: "+rdsAge(rds,"last_any_age_ms")+"\nPI: "+rdsValue(rds,"pi")+" · "+rdsAge(rds,"pi_age_ms")+"\nECC: "+rdsValue(rds,"ecc")+" · "+rdsAge(rds,"ecc_age_ms")+"\nRT+: "+rdsValue(rds,"rt_plus_tags")+" · "+rdsAge(rds,"rt_plus_age_ms")+"\nAF bayrağı: "+rdsValue(fm,"af_enabled")+"\nAF başlangıcı: "+rdsAge(rds,"af_started_age_ms")+"\nAF frekansı (kHz): "+rdsValue(rds,"af_received_frequency_khz")+" · "+rdsAge(rds,"af_received_age_ms")+"\nAF listesi / CT: API'de yok");
            String route=fm.optString("audio_route_requested","");
            put(audioInfo,!reading.radioOn?"FM kapalı":fm.has("audio_policy_speaker") && !fm.isNull("audio_policy_speaker")?
                fm.optBoolean("audio_policy_speaker")?"Android FM: HOPARLÖR":fm.optBoolean("headset")?"Android FM: KULAKLIK":"Android FM: VARSAYILAN":
                route.equals("speaker")?"Son seçim: HOPARLÖR":route.equals("headset")?"Son seçim: KULAKLIK":"Çıkış bilgisi alınamadı");
            level.observe(fm.optLong(fm.has("stream_volume_raw")?"stream_volume_raw":"volume_raw",-1),
                fm.optLong(fm.has("stream_max_volume_raw")?"stream_max_volume_raw":"max_volume_raw",-1),reading.radioOn);
            lastVolumeReadingAt=level.available()?now-age:-1;
            liveVolumeKnown=level.available();
        }
        renderVolume(now);
        put(protection,service==null?"Servis bilgisi yok":"Wake lock: "+yes(service,"wake_lock_held")+"\nForeground: "+yes(service,"system_foreground"));
        put(diagnostics,"Kuyruk "+snapshot.optLong("journal_queued")+" · Taşma "+snapshot.optLong("journal_overflow")+"\nCallback kaybı "+snapshot.optLong("callback_queue_drops"));
        renderCommand(result,snapshot,userRequest,userAction,userSentAt,now);
        renderCommand(audioResult,snapshot,audioRequest,audioAction,audioSentAt,now);
        JSONObject command=response(snapshot,userRequest);
        if(command!=null && !userRequest.equals(announcedRequest)){
            announcedRequest=userRequest;
            if(!command.optBoolean("ok"))notice(label(userAction)+" başarısız; hata ekranda.");
            else if(!"volume".equals(userAction))notice(label(userAction)+" tamamlandı.");
        }
        if(level.pending() && volumeRequest==null && visible){handler.removeCallbacks(sendVolume);handler.post(sendVolume);}
    }
    private void askName(final JSONObject pending){
        final String id=pending.optString("recording_id");
        if(!visible||id.length()==0||id.equals(promptedRecording)||namingDialog!=null)return;
        promptedRecording=id;
        final EditText name=new EditText(this);name.setSingleLine(true);name.setText(pending.optString("default_name"));name.setSelectAllOnFocus(true);
        namingDialog=new AlertDialog.Builder(this).setTitle(pending.optBoolean("partial")?"Kısmi kaydı adlandır":"Kaydı adlandır")
            .setMessage("WAV dosyası Music/FMWeather klasörüne kaydedilecek.").setView(name).setCancelable(false)
            .setNegativeButton("Sonra",null).setPositiveButton("Kaydet",null).create();
        namingDialog.setOnDismissListener(new DialogInterface.OnDismissListener(){public void onDismiss(DialogInterface dialog){namingDialog=null;}});
        namingDialog.show();namingDialog.getButton(DialogInterface.BUTTON_POSITIVE).setOnClickListener(new View.OnClickListener(){public void onClick(View v){
            try{String valid=RecordingFile.safeName(name.getText().toString());saveRequest=send("audio_record_save",null,true,id,valid);saveSentAt=SystemClock.elapsedRealtime();namingDialog.dismiss();}
            catch(RuntimeException e){name.setError("Geçerli bir dosya adı yaz.");}
        }});
    }
    private void renderVolume(long now){
        boolean known=liveVolumeKnown && level.available() && lastVolumeReadingAt>=0 && now-lastVolumeReadingAt<=LiveReading.STATUS_MAX_AGE_MS;
        put(volumeValue,known?level.actual()+" / "+level.maximum()+"\n"+(level.pending()?"Hedef: "+level.target():"FM ses seviyesi"):
            "— / —\n"+(level.pending()?"Hedef: "+level.target():"Güncel ölçüm yok"));
        // Do not disable a pressed control during a transient poll or volume transaction.
        // The click validates freshness, and the service validates actual FM state.
    }
    private void renderCommand(TextView view,JSONObject snapshot,String id,String action,long sentAt,long now){
        if(id==null)return;
        JSONObject reply=response(snapshot,id);
        if(reply==null){put(view,label(action)+(now-sentAt>12000?" · Yanıt alınamadı\nTeşhis ve geçmiş bölümünü kontrol et.":" · Gönderildi\nServis sonucu bekleniyor."));view.setTextColor(ORANGE);return;}
        boolean ok=reply.optBoolean("ok");
        put(view,label(action)+(ok?" · Tamamlandı\n"+(action.startsWith("audio_")?"Çıkış seçimini dinleyerek doğrula.":"Güncel ölçümü kontrol et."):" · HATA\n"+value(reply,"error","Ayrıntı alınamadı")));
        view.setTextColor(ok?GREEN:ORANGE);
    }
    private void showDiagnostics(){
        final JSONObject snapshot=latest;
        String detail=Build.MODEL+" · API "+Build.VERSION.SDK_INT+"\nBu pencere açıldığı anın kaydıdır.\n\n";
        try{detail+=snapshot==null?"Servis yanıtı yok":snapshot.toString(2);}catch(Exception e){detail+=String.valueOf(snapshot);}
        new AlertDialog.Builder(this).setTitle("Teşhis ve geçmiş · anlık kayıt").setMessage(detail)
            .setPositiveButton("Kapat",null).setNeutralButton("JSON kopyala",new DialogInterface.OnClickListener(){public void onClick(DialogInterface dialog,int which){
                ClipboardManager clipboard=(ClipboardManager)getSystemService(CLIPBOARD_SERVICE);
                clipboard.setPrimaryClip(ClipData.newPlainText("FM Weather teşhis",snapshot==null?"{}":snapshot.toString()));notice("Teşhis kopyalandı.");
            }}).show();
    }
    private void commandError(RuntimeException e){
        userRequest=null;userAction=null;pendingTune=null;audioRequest=null;audioAction=null;
        String message="Komut hatası: "+e.getMessage();put(result,message);result.setTextColor(ORANGE);put(audioResult,message);audioResult.setTextColor(ORANGE);notice(message);
    }
    private void notice(String message){if(toast!=null)toast.cancel();toast=Toast.makeText(this,message,Toast.LENGTH_SHORT);toast.show();}
    private static String label(String action){
        if("start".equals(action))return "FM açma";if("stop".equals(action))return "FM kapatma";
        if("tune".equals(action))return "Frekans ayarı";if("rds_on".equals(action))return "RDS açma";
        if("audio_record_start".equals(action))return "WAV kaydı başlat";if("audio_record_stop".equals(action))return "WAV kaydı durdur";if("audio_record_save".equals(action))return "Kaydı adlandır";if("audio_stream_start".equals(action))return "PCM başlat";if("audio_digital_stop".equals(action))return "Dijital durdur";if("rds_off".equals(action))return "RDS kapatma";if("audio_speaker".equals(action))return "Telefon hoparlörü (zorunlu)";
        if("audio_headset".equals(action))return "Kablolu kulaklık seçimi";if("volume".equals(action))return "Ses ayarı";
        if("status".equals(action))return "Durum yenileme";return action==null?"Komut":action;
    }
    private static String nullable(JSONObject o,String key){return o==null || o.isNull(key)?null:o.optString(key);}
    private static String yes(JSONObject o,String key){return o==null || o.isNull(key)?"bilinmiyor":o.optBoolean(key)?"evet":"hayır";}
    private static String value(JSONObject o,String key,String empty){return o==null || o.isNull(key)?empty:o.optString(key);}
    private static String ageText(long ms){return ms<0?"—":String.format(Locale.US,"%.1f sn",ms/1000.0).replace('.',',');}
    private static void put(TextView view,String value){if(!value.contentEquals(view.getText()))view.setText(value);}
    private Button button(LinearLayout parent,String label,final String action,int color){
        Button b=new Button(this);b.setTag("button_"+action);b.setText(label);b.setTextSize(14);b.setTextColor(BG);b.setSingleLine(true);b.setEllipsize(TextUtils.TruncateAt.END);
        b.setMinWidth(0);b.setMinimumWidth(0);b.setMinHeight(0);b.setMinimumHeight(0);b.setPadding(dp(4),0,dp(4),0);
        StateListDrawable states=new StateListDrawable();
        states.addState(new int[]{-android.R.attr.state_enabled},shape(0xff556078,7));
        states.addState(new int[]{android.R.attr.state_pressed},shape(0xffe3f3ff,7));states.addState(new int[]{},shape(color,7));
        b.setBackgroundDrawable(states);b.setLongClickable(false);
        LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(parent.getOrientation()==LinearLayout.HORIZONTAL?0:-1,dp(48),parent.getOrientation()==LinearLayout.HORIZONTAL?1:0);
        p.setMargins(dp(2),dp(6),dp(2),0);parent.addView(b,p);
        b.setOnClickListener(new View.OnClickListener(){public void onClick(View view){click(action);}});return b;
    }
    private LinearLayout card(LinearLayout parent,String title){
        LinearLayout box=column();box.setPadding(dp(12),dp(12),dp(12),dp(12));box.setBackgroundDrawable(shape(CARD,10));
        LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-1,-2);p.setMargins(0,dp(10),0,0);parent.addView(box,p);
        text(box,title,11,MUTED,1,"card_"+title).setPadding(0,0,0,dp(6));return box;
    }
    private TextView text(LinearLayout parent,String value,int size,int color,int lines,String tag){
        TextView t=new TextView(this);t.setTag(tag);t.setText(value);t.setTextSize(size);t.setTextColor(color);t.setLineSpacing(dp(2),1);
        t.setLines(lines);t.setEllipsize(TextUtils.TruncateAt.END);t.setGravity(Gravity.TOP);
        // Live values are updated while visible: never start text-selection ActionMode on them.
        t.setTextIsSelectable(false);t.setLongClickable(false);t.setFocusable(false);
        parent.addView(t,new LinearLayout.LayoutParams(-1,-2));return t;
    }
    private LinearLayout column(){LinearLayout l=new LinearLayout(this);l.setOrientation(LinearLayout.VERTICAL);return l;}
    private LinearLayout row(){LinearLayout l=new LinearLayout(this);l.setOrientation(LinearLayout.HORIZONTAL);l.setGravity(Gravity.CENTER_VERTICAL);return l;}
    private GradientDrawable shape(int color,int radius){GradientDrawable d=new GradientDrawable();d.setColor(color);d.setCornerRadius(dp(radius));return d;}
    private int dp(int n){return Math.round(n*getResources().getDisplayMetrics().density);}
}
