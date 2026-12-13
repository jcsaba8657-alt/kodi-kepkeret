import os
import threading
import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

addon = xbmcaddon.Addon()
def announce():
    try:
        folder=xbmcvfs.translatePath(addon.getAddonInfo("profile"))
        os.environ.setdefault("FRAME_DATA", folder)
        os.environ.setdefault("FRAME_SHARE", "/storage/pictures/Kepkeret")
        os.environ["FRAME_KODI"]="1"
        import server
        xbmcgui.Dialog().notification("Képkeret", "PIN: "+server.PIN+"  ·  8098-as port", xbmcgui.NOTIFICATION_INFO, 12000)
        service=server.serve()
        thread=threading.Thread(target=service.serve_forever,daemon=True)
        thread.start()
        monitor=xbmc.Monitor()
        while not monitor.waitForAbort(1):
            if not thread.is_alive():
                break
        service.shutdown()
        service.server_close()
        server.STOP.set()
    except Exception as e:
        xbmc.log("Képkeret indítási hiba: "+type(e).__name__,xbmc.LOGERROR)
        xbmcgui.Dialog().notification("Képkeret","Nem indult el a helyi képkeret.",xbmcgui.NOTIFICATION_ERROR,7000)

if __name__=="__main__":
    announce()
