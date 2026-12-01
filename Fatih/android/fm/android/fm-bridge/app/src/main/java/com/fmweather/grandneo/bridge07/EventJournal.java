package com.fmweather.grandneo.bridge07;

import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.database.sqlite.SQLiteOpenHelper;
import android.os.SystemClock;
import java.util.UUID;
import org.json.JSONArray;
import org.json.JSONObject;

/** Durable, bounded, acknowledged queue. Old unacknowledged events are never evicted. */
final class EventJournal extends SQLiteOpenHelper {
    private static final int CAPACITY = 10000;
    EventJournal(Context c) { super(c, "events.db", null, 1); }
    @Override public void onConfigure(SQLiteDatabase db) { db.execSQL("PRAGMA synchronous=FULL"); }
    @Override public void onCreate(SQLiteDatabase db) {
        db.execSQL("CREATE TABLE events(seq INTEGER PRIMARY KEY AUTOINCREMENT,payload TEXT NOT NULL)");
        db.execSQL("CREATE TABLE counters(name TEXT PRIMARY KEY,value INTEGER NOT NULL)");
        db.execSQL("INSERT INTO counters VALUES('overflow',0)");
    }
    @Override public void onUpgrade(SQLiteDatabase db, int oldVersion, int newVersion) {
        throw new IllegalStateException("Migration required");
    }
    synchronized JSONObject append(String session, String kind, JSONObject payload) {
        SQLiteDatabase db = getWritableDatabase();
        db.beginTransaction();
        Cursor c = null;
        JSONObject accepted = null;
        try {
            c = db.rawQuery("SELECT COUNT(*) FROM events", null);
            c.moveToFirst();
            if (c.getInt(0) >= CAPACITY) {
                db.execSQL("UPDATE counters SET value=value+1 WHERE name='overflow'");
            } else {
                JSONObject event = Json.object("event_id", UUID.randomUUID().toString(), "kind", kind,
                    "session_id", session, "wall_time_ms", System.currentTimeMillis(),
                    "monotonic_ms", SystemClock.elapsedRealtime(), "time_source", "UNVERIFIED", "payload", payload);
                ContentValues values = new ContentValues();
                values.put("payload", event.toString());
                long row = db.insertOrThrow("events", null, values);
                try { event.put("seq",row); } catch(Exception e) { throw new IllegalStateException(e); }
                accepted = event;
            }
            db.setTransactionSuccessful();
        } finally {
            if (c != null) c.close();
            db.endTransaction();
        }
        return accepted;
    }
    synchronized long count() {
        Cursor c=getReadableDatabase().rawQuery("SELECT COUNT(*) FROM events",null);
        try {c.moveToFirst();return c.getLong(0);}finally{c.close();}
    }
    synchronized void acknowledge(long seq) {
        if (seq < 0) throw new IllegalArgumentException("negative ack");
        getWritableDatabase().delete("events", "seq<=?", new String[]{String.valueOf(seq)});
    }
    synchronized JSONArray page() {
        JSONArray result = new JSONArray();
        Cursor c = getReadableDatabase().rawQuery("SELECT seq,payload FROM events ORDER BY seq LIMIT 128", null);
        try {
            while (c.moveToNext()) {
                try {
                    JSONObject item = new JSONObject(c.getString(1));
                    item.put("seq", c.getLong(0));
                    result.put(item);
                } catch (Exception e) { throw new IllegalStateException("Corrupt journal", e); }
            }
        } finally { c.close(); }
        return result;
    }
    synchronized long overflow() {
        Cursor c = getReadableDatabase().rawQuery("SELECT value FROM counters WHERE name='overflow'", null);
        try { c.moveToFirst(); return c.getLong(0); } finally { c.close(); }
    }
}
