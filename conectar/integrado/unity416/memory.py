"""Carry a verified game-local translation snapshot across adapter revisions."""
def edit_memory(t):
    anchor='        temp=temporary_cache(side)\n        try:\n            db=open_cache(temp,"rw")'
    assert t.count(anchor)==1
    t=t.replace(anchor,'''        # An adapter upgrade never replaces the previous database. A copy
        # of its snapshot is imported only after the normal integrity, schema
        # and game-hash verification. An invalid candidate cannot block startup.
        migration=side/"translation-memory-v1.migration.sqlite3"
        if cache_exists(migration):
            try:
                source=verified_snapshot(migration,self.game)
                try:
                    temp=temporary_cache(side)
                    try:
                        dest=open_cache(temp,"rw")
                        try:copy_cache(source,dest,self.game,"recovered")
                        finally:dest.close()
                        if temp.stat().st_size>MAX_SNAPSHOT_BYTES:fail("CACHE_COPY_LIMIT")
                        flush_cache(temp);os.link(temp,self.recovered)
                    finally:cleanup_cache_temp(temp)
                finally:source.close()
                self.path=self.recovered;self.cache_state="recovered";self.backup_state="verified"
                self.db=self._open_existing(self.path,"recovered");return
            except (OSError,ValueError,sqlite3.DatabaseError,CacheDamage):
                if cache_exists(self.recovered):raise
        temp=temporary_cache(side)
        try:
            db=open_cache(temp,"rw")''')
    anchor='''        if row and row[1] in ("opus", "authored") and surface_valid(u,row[0],self.quality):
            return row
        return None'''
    assert t.count(anchor)==1
    t=t.replace(anchor,'''        if row and row[1] in ("opus", "authored") and surface_valid(u,row[0],self.quality):
            return row
        # Reuse an old visible caption for the canonical scenario identity
        # only if every matching translation agrees, within the exact same
        # game, model identity, language and resource revision. Load a bounded
        # index once; do not run an unindexed SQL scan for each new scene.
        if u.resource=="runtime/scenario" and cache_exists(self.side/"translation-memory-v1.migration.sqlite3"):
            if not hasattr(self,"_revision_rows"):
                self._revision_rows={}
                old=self.db.execute("SELECT locale,original,resource_sha,target,origin FROM ra_memory WHERE identity=? AND game=? AND resource IN ('runtime/tmp','runtime/ugui') LIMIT 8193",(self.identity,self.game)).fetchall()
                if len(old)<=8192:
                    for locale,original,sha,target,origin in old:
                        k=(locale,original,sha)
                        if k not in self._revision_rows:self._revision_rows[k]=(target,origin)
                        elif self._revision_rows[k] is not None and self._revision_rows[k][0]!=target:self._revision_rows[k]=None
            row=self._revision_rows.get((u.locale,u.text,u.resource_sha256))
            if row and row[1] in ("opus","authored") and surface_valid(u,row[0],self.quality):return row
        return None''')
    return t
