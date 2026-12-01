package com.fmweather.grandneo.bridge07;

import java.io.File;
import java.io.IOException;
import java.io.RandomAccessFile;
import java.util.Arrays;
import java.util.Locale;
import java.util.UUID;

/** One WAV writer, owned only by the capture thread. Pending files survive app restarts. */
final class RecordingFile {
    static final long MAX_DATA=(0xffffffffL-44L)&~3L;
    static final String PREFIX=".pending-", PARTIAL=".partial-";
    static final class Pending {
        final File file; final String name,id; final boolean partial;
        Pending(File f) {
            file=f; partial=f.getName().startsWith(PARTIAL);
            name=f.getName().substring((partial?PARTIAL:PREFIX).length());
            id=name.substring(22,58);
        }
    }
    final File part;
    final String name;
    private RandomAccessFile out;
    private long data;
    RecordingFile(File dir,String name)throws IOException {
        this.name=name;
        if(!dir.isDirectory()&&!dir.mkdirs())throw new IOException("RECORD_DIRECTORY_UNAVAILABLE");
        part=new File(dir,".incomplete-"+name+".part");
        if(!part.createNewFile())throw new IOException("RECORD_FILE_EXISTS");
        try {out=new RandomAccessFile(part,"rw");header(out,0);}
        catch(IOException e){if(out!=null)try{out.close();}catch(IOException ignored){}throw e;}
    }
    static String defaultName(String date,String id,long number){
        if(!date.matches("[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}-[0-9]{2}-[0-9]{2}")||!UUID.fromString(id).toString().equals(id)||number<1)throw new IllegalArgumentException("INVALID_RECORD_ID");
        return date+" - "+id+" - #"+String.format(Locale.US,"%06d",number)+".wav";
    }
    static String safeName(String input){
        if(input==null)throw new IllegalArgumentException("INVALID_RECORD_NAME");
        String s=input.trim();
        if(!s.toLowerCase(Locale.US).endsWith(".wav"))s+=".wav";
        if(s.getBytes(java.nio.charset.Charset.forName("UTF-8")).length>200||s.length()>120||s.length()<5||s.startsWith(".")||s.endsWith(" "))throw new IllegalArgumentException("INVALID_RECORD_NAME");
        for(int i=0;i<s.length();i++){char c=s.charAt(i);if(Character.isISOControl(c)||c==47||c==92||c==58||c==42||c==63||c==34||c==60||c==62||c==124)throw new IllegalArgumentException("INVALID_RECORD_NAME");}
        // FAT/Windows reserved device basenames.
        String stem=s.substring(0,s.indexOf('.')).trim();
        if(stem.matches("(?i)CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]"))throw new IllegalArgumentException("INVALID_RECORD_NAME");
        return s;
    }
    static Pending pending(File dir)throws IOException {
        if(!dir.exists())return null;
        File[] fs=dir.listFiles(); if(fs==null)throw new IOException("RECORD_DIRECTORY_UNAVAILABLE");
        Arrays.sort(fs);
        for(File f:fs){String n=f.getName();String prefix=n.startsWith(PREFIX)?PREFIX:n.startsWith(PARTIAL)?PARTIAL:null;
            if(prefix!=null&&f.isFile()&&n.substring(prefix.length()).matches("[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}-[0-9]{2}-[0-9]{2} - [0-9a-f-]{36} - #[0-9]{6,19}\\.wav"))return new Pending(f);
        }return null;
    }
    static int incompleteCount(File dir)throws IOException {
        if(!dir.exists())return 0;
        File[] files=dir.listFiles();if(files==null)throw new IOException("RECORD_DIRECTORY_UNAVAILABLE");
        int count=0;for(File f:files)if(f.isFile()&&f.getName().startsWith(".incomplete-")&&f.getName().endsWith(".part"))count++;
        return count;
    }
    static File save(File dir,String id,String requested)throws IOException {
        Pending p=pending(dir);if(p==null||!p.id.equals(id))throw new IOException("RECORD_PENDING_ID_MISMATCH");
        String name=safeName(requested==null?p.name:requested);File target=new File(dir,name);
        if(target.exists())throw new IOException("RECORD_NAME_EXISTS");
        if(!p.file.renameTo(target))throw new IOException("RECORD_RENAME_FAILED");return target;
    }
    void write(byte[] b)throws IOException {
        if(b.length==0||b.length%4!=0||data+b.length>MAX_DATA)throw new IOException("RECORD_SIZE_OR_ALIGNMENT_LIMIT");
        out.write(b);data+=b.length;
    }
    long frames(){return data/4;}
    void finish(boolean partial)throws IOException {
        if(out==null)return;
        RandomAccessFile f=out;out=null;
        try {
            // Truncate any partially written final block; only successful writes count.
            f.setLength(44+data); f.seek(0);header(f,data);f.getFD().sync();
        }finally{f.close();}
        if(data==0)throw new IOException("RECORD_NO_AUDIO");
        File dest=new File(part.getParentFile(),(partial?PARTIAL:PREFIX)+name);
        if(dest.exists()||!part.renameTo(dest))throw new IOException("RECORD_FINALIZE_FAILED");
    }
    private static void le(RandomAccessFile f,long value,int count)throws IOException{for(int i=0;i<count;i++)f.write((int)(value>>(8*i))&255);}
    static void header(RandomAccessFile f,long size)throws IOException{
        f.writeBytes("RIFF");le(f,36+size,4);f.writeBytes("WAVEfmt ");le(f,16,4);le(f,1,2);le(f,2,2);le(f,44100,4);le(f,176400,4);le(f,4,2);le(f,16,2);f.writeBytes("data");le(f,size,4);
    }
}
