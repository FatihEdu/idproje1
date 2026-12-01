package com.fmweather.grandneo.bridge07;

import android.content.Context;
import android.media.AudioManager;
import android.os.IBinder;
import android.os.Parcel;
import android.os.RemoteException;
import android.provider.Settings;
import java.lang.reflect.InvocationTargetException;

/** GT-I9060/API17 only. Contracts independently inspected in the supplied ODEX. */
final class SamsungAudio implements RadioAudio.Output {
    private static final int FM_STREAM=10;
    private static final String AUDIO="android.media.IAudioService";
    private final AudioManager manager;
    private final Context managerContext;
    SamsungAudio(Context context){managerContext=context;manager=(AudioManager)context.getSystemService(Context.AUDIO_SERVICE);}
    private Object call(int code,Boolean argument) throws Exception {
        IBinder service=(IBinder)Class.forName("android.os.ServiceManager").getMethod("getService",String.class).invoke(null,"audio");
        if(service==null)throw new RemoteException("AUDIO_BINDER_DEAD");
        if(!AUDIO.equals(service.getInterfaceDescriptor()))throw new SecurityException("Unexpected audio interface");
        Parcel data=Parcel.obtain(),reply=Parcel.obtain();
        try {
            data.writeInterfaceToken(AUDIO);
            if(argument!=null)data.writeInt(argument.booleanValue()?1:0);
            if(!service.transact(code,data,reply,0))throw new RemoteException("Unknown audio transaction");
            reply.readException();
            return code==71?Boolean.valueOf(reply.readInt()!=0):null;
        } finally {reply.recycle();data.recycle();}
    }
    public void speaker(boolean enabled) throws Exception {call(70,Boolean.valueOf(enabled));}
    public boolean speaker() throws Exception {return ((Boolean)call(71,null)).booleanValue();}
    public void volume(int value){manager.setStreamVolume(FM_STREAM,value,0);}
    public int volume(){return manager.getStreamVolume(FM_STREAM);}
    public int maximum(){return manager.getStreamMaxVolume(FM_STREAM);}
    public void syncMute() throws Exception {
        // Samsung's app also clears this HAL mute after tuning / selecting output.
        // Preserve an intentional zero volume; never unmute zero unconditionally.
        boolean muted=volume()==0 || Settings.System.getInt(managerContext.getContentResolver(),"all_sound_off",0)!=0;
        String parameter=muted?"fm_radio_mute=1":"fm_radio_mute=0";
        try {AudioManager.class.getMethod("setParameters",String.class).invoke(manager,parameter);}
        catch(InvocationTargetException e){
            Throwable cause=e.getCause();if(cause instanceof Exception)throw (Exception)cause;throw e;
        }
    }
}
