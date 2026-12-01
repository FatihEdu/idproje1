package com.fmweather.grandneo.bridge07;
import java.io.*;
import java.nio.file.Files;
import java.util.Arrays;
final class RecordingFileTest {
    static int checks;
    static void check(boolean b){if(!b)throw new AssertionError("check "+(checks+1));checks++;}
    interface Task{void run()throws Exception;}
    static void rejects(Task t)throws Exception{boolean rejected=false;try{t.run();}catch(IOException e){rejected=true;}catch(IllegalArgumentException e){rejected=true;}check(rejected);}
    static long le(byte[] b,int offset,int n){long result=0;for(int i=0;i<n;i++)result|=((long)b[offset+i]&255)<<(8*i);return result;}
    public static void main(String[] args)throws Exception{
        final File dir=Files.createTempDirectory("recording-test").toFile();
        final String id="e7346f0a-7d35-4df8-a9d7-f2bee9857c26";
        final String name=RecordingFile.defaultName("2026-11-29 17-30-00",id,1);
        check(name.equals("2026-11-29 17-30-00 - "+id+" - #000001.wav"));
        check(RecordingFile.pending(dir)==null);
        final RecordingFile rec=new RecordingFile(dir,name);
        check(RecordingFile.incompleteCount(dir)==1);check(RecordingFile.pending(dir)==null);
        rejects(new Task(){public void run()throws Exception{rec.write(new byte[3]);}});
        byte[] pcm={1,2,3,4,5,6,7,8};rec.write(pcm);check(rec.frames()==2);rec.finish(false);
        check(RecordingFile.incompleteCount(dir)==0);RecordingFile.Pending p=RecordingFile.pending(dir);
        check(p!=null&&p.id.equals(id)&&p.name.equals(name)&&!p.partial);
        byte[] b=Files.readAllBytes(p.file.toPath());check(b.length==52);check(new String(b,0,4,"ASCII").equals("RIFF"));
        check(le(b,4,4)==44);check(new String(b,8,8,"ASCII").equals("WAVEfmt "));check(le(b,20,2)==1);check(le(b,22,2)==2);check(le(b,24,4)==44100);check(le(b,28,4)==176400);check(le(b,32,2)==4);check(le(b,34,2)==16);check(le(b,40,4)==8);check(Arrays.equals(Arrays.copyOfRange(b,44,52),pcm));
        rejects(new Task(){public void run()throws Exception{RecordingFile.save(dir,"other",null);}});
        for(final String invalid:new String[]{"../a","a/b","a\\b","CON","NUL.wav","a:b","a?b","",".hidden","a\nb"})rejects(new Task(){public void run(){RecordingFile.safeName(invalid);}});
        File target=new File(dir,"existing.wav");check(target.createNewFile());
        rejects(new Task(){public void run()throws Exception{RecordingFile.save(dir,id,"existing");}});check(RecordingFile.pending(dir)!=null);
        File saved=RecordingFile.save(dir,id,"Radyo kaydı");check(saved.getName().equals("Radyo kaydı.wav"));check(Arrays.equals(b,Files.readAllBytes(saved.toPath())));check(RecordingFile.pending(dir)==null);
        RecordingFile partial=new RecordingFile(dir,RecordingFile.defaultName("2026-11-29 17-30-00",id,2));partial.write(pcm);partial.finish(true);check(RecordingFile.pending(dir).partial);check(RecordingFile.save(dir,id,null).getName().endsWith("#000002.wav"));
        final RecordingFile empty=new RecordingFile(dir,RecordingFile.defaultName("2026-11-29 17-30-00",id,3));rejects(new Task(){public void run()throws Exception{empty.finish(false);}});check(RecordingFile.incompleteCount(dir)==1);check(RecordingFile.pending(dir)==null);
        for(File f:dir.listFiles())f.delete();dir.delete();System.out.println("RecordingFile checks: "+checks+" PASS");
    }
}
