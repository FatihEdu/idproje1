import socket, threading, struct, unittest
from fm_stream import chunks, exact
TOKEN='a'*32
SESSION='test-session'
class TestStream(unittest.TestCase):
    def run_blocks(self,blocks,hello=None):
        a,b=socket.socketpair();self.addCleanup(a.close);self.addCleanup(b.close)
        b.sendall((hello or 'FMP1 '+SESSION+'\n').encode()+b''.join(blocks));b.shutdown(socket.SHUT_WR)
        return chunks(a,SESSION,TOKEN)
    def test_contiguous_and_gap(self):
        g=self.run_blocks([struct.pack('!qI',5,8)+b'abcdefgh',struct.pack('!qI',7,4)+b'abcd',struct.pack('!qI',10,4)+b'1234'])
        self.assertEqual(next(g),(5,0,b'abcdefgh'));self.assertEqual(next(g),(7,0,b'abcd'));self.assertEqual(next(g),(10,2,b'1234'));self.assertRaises(EOFError,next,g)
    def test_bad_size(self):self.assertRaises(ValueError,next,self.run_blocks([struct.pack('!qI',0,3)]))
    def test_bad_sequence(self):
        g=self.run_blocks([struct.pack('!qI',0,4)+b'1234',struct.pack('!qI',0,4)+b'5678']);next(g);self.assertRaises(ValueError,next,g)
    def test_session(self):self.assertRaises(ValueError,next,self.run_blocks([],hello='FMP1 evil-session\n'))
    def test_truncated(self):self.assertRaises(EOFError,next,self.run_blocks([struct.pack('!qI',0,8)+b'1234']))
    def test_oversize(self):self.assertRaises(ValueError,next,self.run_blocks([struct.pack('!qI',0,8196)]))
    def test_token(self):
        a,b=socket.socketpair();self.addCleanup(a.close);self.addCleanup(b.close);self.assertRaises(ValueError,next,chunks(a,SESSION,'x'))
if __name__=='__main__':unittest.main()
