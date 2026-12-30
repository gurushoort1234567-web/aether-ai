import tempfile, unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
from agent_core import create_profile
import storage_adapter

class StorageAdapterTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir=tempfile.TemporaryDirectory()
        self.db=str(Path(self.temp_dir.name)/"storage.sqlite3")
        self.a=create_profile("Storage A",self.db)["user_id"]
        self.b=create_profile("Storage B",self.db)["user_id"]
        self.client=MagicMock()
        self.patcher=patch.object(storage_adapter,"_s3_client",return_value=(self.client,"uploads"))
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
    def tearDown(self): self.temp_dir.cleanup()
    def test_upload_metadata_and_owner_scoped_list(self):
        r=storage_adapter.upload_object(self.a,"../private note.txt",b"hello","text/plain",self.db)
        self.assertEqual(r["filename"],"private note.txt")
        self.assertEqual(len(storage_adapter.list_user_objects(self.a,db_path=self.db)),1)
        self.assertEqual(storage_adapter.list_user_objects(self.b,db_path=self.db),[])
        self.client.put_object.assert_called_once()
    def test_other_profile_cannot_download(self):
        r=storage_adapter.upload_object(self.a,"private.txt",b"private","text/plain",self.db)
        with self.assertRaisesRegex(ValueError,"not found"):
            storage_adapter.create_download_url(self.b,r["object_id"],db_path=self.db)
    def test_owner_gets_presigned_url(self):
        r=storage_adapter.upload_object(self.a,"private.txt",b"private","text/plain",self.db)
        self.client.generate_presigned_url.return_value="https://signed.example.test"
        got=storage_adapter.create_download_url(self.a,r["object_id"],300,self.db)
        self.assertEqual(got["url"],"https://signed.example.test")
    def test_rejects_empty_and_oversized_files(self):
        with self.assertRaisesRegex(ValueError,"non-empty"):
            storage_adapter.upload_object(self.a,"empty.txt",b"","text/plain",self.db)
        with self.assertRaisesRegex(ValueError,"10 MiB"):
            storage_adapter.upload_object(self.a,"large.bin",b"x"*(storage_adapter.MAX_UPLOAD_BYTES+1),"application/octet-stream",self.db)
    def test_unknown_profile_rejected_before_upload(self):
        with self.assertRaisesRegex(ValueError,"not found"):
            storage_adapter.upload_object("unknown","file.txt",b"x","text/plain",self.db)
        self.client.put_object.assert_not_called()

if __name__=="__main__": unittest.main()
