import socket
for unread in (False,True):
 a,b=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET);b.send(b'event')
 if unread:a.send(b'ack')
 b.close()
 try: print('unread_ack',unread,'first',repr(a.recv(20)),'second',repr(a.recv(20)))
 except OSError as e:print('unread_ack',unread,'error',repr(e))
 a.close()
