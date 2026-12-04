"""Isolated Windows spooler process; never emits payloads or credentials."""
import ctypes,json,os,sys
from ctypes import wintypes as W

def main():
    if os.name!='nt':raise RuntimeError('Windows only')
    dll=ctypes.WinDLL('winspool.drv',use_last_error=True)
    class PRINTER_INFO_4(ctypes.Structure):_fields_=[('pPrinterName',W.LPWSTR),('pServerName',W.LPWSTR),('Attributes',W.DWORD)]
    dll.EnumPrintersW.argtypes=[W.DWORD,W.LPWSTR,W.DWORD,W.LPBYTE,W.DWORD,ctypes.POINTER(W.DWORD),ctypes.POINTER(W.DWORD)];dll.EnumPrintersW.restype=W.BOOL
    needed=W.DWORD();count=W.DWORD();ok=dll.EnumPrintersW(6,None,4,None,0,ctypes.byref(needed),ctypes.byref(count))
    if not ok and ctypes.get_last_error()!=122:raise RuntimeError('Enumeration unavailable')
    if needed.value>1024*1024:raise RuntimeError('Enumeration limit')
    if needed.value:
        buffer=ctypes.create_string_buffer(needed.value)
        if not dll.EnumPrintersW(6,None,4,ctypes.cast(buffer,W.LPBYTE),needed,ctypes.byref(needed),ctypes.byref(count)):raise RuntimeError('Enumeration failed')
        if count.value>200:raise RuntimeError('Queue limit')
        printers=ctypes.cast(buffer,ctypes.POINTER(PRINTER_INFO_4));names=[printers[i].pPrinterName for i in range(count.value)]
    else:names=[]
    if sys.argv[1]=='enumerate':print(json.dumps(names));return
    if sys.argv[1]!='submit' or len(sys.argv)!=5:raise RuntimeError('Unknown operation')
    name,path,job=sys.argv[2:];raw=open(path,'rb').read(2*1024*1024+1)
    if name not in names or not 0<len(raw)<=2*1024*1024:raise RuntimeError('Unsupported queue/payload')
    handle=W.HANDLE();dll.OpenPrinterW.argtypes=[W.LPWSTR,ctypes.POINTER(W.HANDLE),ctypes.c_void_p];dll.OpenPrinterW.restype=W.BOOL
    dll.ClosePrinter.argtypes=[W.HANDLE];dll.ClosePrinter.restype=W.BOOL
    class DOC_INFO_1(ctypes.Structure):_fields_=[('pDocName',W.LPWSTR),('pOutputFile',W.LPWSTR),('pDatatype',W.LPWSTR)]
    dll.StartDocPrinterW.argtypes=[W.HANDLE,W.DWORD,ctypes.POINTER(DOC_INFO_1)];dll.StartDocPrinterW.restype=W.DWORD
    dll.StartPagePrinter.argtypes=[W.HANDLE];dll.StartPagePrinter.restype=W.BOOL
    dll.EndPagePrinter.argtypes=[W.HANDLE];dll.EndPagePrinter.restype=W.BOOL
    dll.EndDocPrinter.argtypes=[W.HANDLE];dll.EndDocPrinter.restype=W.BOOL
    dll.WritePrinter.argtypes=[W.HANDLE,ctypes.c_void_p,W.DWORD,ctypes.POINTER(W.DWORD)];dll.WritePrinter.restype=W.BOOL
    if not dll.OpenPrinterW(name,ctypes.byref(handle),None):raise RuntimeError('Open queue failed')
    try:
        document=DOC_INFO_1('ApexPOS '+job,None,'RAW');spool=dll.StartDocPrinterW(handle,1,ctypes.byref(document))
        if not spool or not dll.StartPagePrinter(handle):raise RuntimeError('Queue submission failed')
        written=W.DWORD();payload=ctypes.create_string_buffer(raw)
        if not dll.WritePrinter(handle,payload,len(raw),ctypes.byref(written)) or written.value!=len(raw):raise RuntimeError('Queue write unconfirmed')
        if not dll.EndPagePrinter(handle) or not dll.EndDocPrinter(handle):raise RuntimeError('Queue finalization unconfirmed')
        print(json.dumps({'spool_id':spool}))
    finally:dll.ClosePrinter(handle)
if __name__=='__main__':
    try:main()
    except Exception:print('Windows spooler operation unconfirmed',file=sys.stderr);sys.exit(1)
