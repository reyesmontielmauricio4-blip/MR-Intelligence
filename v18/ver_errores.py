"""Dibuja los errores: verde = respuesta, azul = acierto, rojo = marcado de más, amarillo = no visto. Uso: ver_errores.py cache conjunto salida.jpg [cuadro]"""
import sys, os; os.environ['CUDA_VISIBLE_DEVICES']=''
n,conj,sal=sys.argv[1:4]; K=int(sys.argv[4]) if len(sys.argv)>4 else 60; sys.argv=['x','medir']; sys.path[:0]=['.','pruebas']
import banco_v18 as B, banco_corredores as C, numpy as np, cv2
v=[]
for f,s in B.secuencias(conj)[:6]:
    fps,N,cu,gt,fam=f(s); z=np.load(f'{B.CACHE}/{n}_{conj}.npz'); m=C.motor(fps,None,{i:z[f'{s}/{i}'] for i in range(N)})
    for i in range(min(K,N)):
        m.modelo.clave=i; im=cu(i); _,info=m.procesar(im,i/fps,dibujar=False)
    ids,ca,fa,fu=gt(i); h=np.array([o['caja'] for o in info['objetivos'] if o['familia'] in fam],float).reshape(-1,4); u=B.iou(ca,h)
    j=np.load(f'{B.CACHE}/juez_{conj}.npz')[f'{s}/{i}'] if os.path.exists(f'{B.CACHE}/juez_{conj}.npz') else np.zeros((0,6)); fu=np.r_[np.asarray(fu,float).reshape(-1,4), j[(j[:,4]>=.5)][:,:4]]
    R=lambda b,c,t=2: cv2.rectangle(im,(int(b[0]),int(b[1])),(int(b[2]),int(b[3])),c,t)
    for b in fu: R(b,(150,150,150),1)
    for k,b in enumerate(ca): R(b,(0,255,0) if len(h) and u[k].max()>=.5 else (0,255,255),1)
    for k,b in enumerate(h): R(b,(255,120,0) if len(ca) and u[:,k].max()>=.5 else ((150,150,150) if len(fu) and B.iou(fu,[b]).max()>=.5 else (0,0,255)))
    w=960; v.append(cv2.resize(im,(w,int(im.shape[0]*w/im.shape[1])))[:540]); cv2.putText(v[-1],s,(8,20),0,.6,(255,255,255),2)
    if v[-1].shape[0]<540: v[-1]=np.vstack([v[-1],np.zeros((540-v[-1].shape[0],w,3),np.uint8)])
cv2.imwrite(sal,np.vstack([np.hstack(v[k:k+2]) for k in range(0,6,2)]),[1,80])
