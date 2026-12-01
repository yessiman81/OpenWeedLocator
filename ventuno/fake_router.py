import socket, os, msgpack, sys, threading
path=sys.argv[1]
if os.path.exists(path): os.unlink(path)
srv=socket.socket(socket.AF_UNIX); srv.bind(path); srv.listen(4)
def h(c):
    u=msgpack.Unpacker(raw=False)
    while (d:=c.recv(4096)):
        u.feed(d)
        for m in u:
            print("RPC", m[2], m[3], flush=True)
            c.sendall(msgpack.packb([1,m[1],None,True]))
while True:
    c,_=srv.accept(); threading.Thread(target=h,args=(c,),daemon=True).start()
