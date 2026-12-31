// Ver el anuncio de una app en el simulador de iPhone (31-12-2026). Solo para probar: no entra en ninguna app.
// Sale por un proxy porque el Pi-hole de casa corta los dominios de Google. El simulador es siempre dispositivo de
// prueba de AdMob: con el bloque REAL sale un anuncio marcado "Test mode" y no cuenta en los informes. No tocarlo nunca.
//   GEO     pais que ve Google: 4 fuera de Europa (sin formulario), 1 Europa. Sin GEO, el de verdad.
//   UNIDAD  bloque real de la app (Ads.swift). Sin UNIDAD, el que ponga la app, que en Debug es el de prueba.
//   SALIDA  fichero donde escribe si pide permiso, que bloque pone y si a los 6, 12, 18 y 24 s hay anuncio.
// 1. Proxy (guardar como proxy.mjs y `node proxy.mjs`):
//    import net from 'node:net'; import dns from 'node:dns'; const r = new dns.promises.Resolver(); r.setServers(['1.1.1.1']);
//    net.createServer((c) => { c.on('error', () => {}); c.once('data', async (d) => { const m = /^CONNECT ([^:]+):(\d+)/.exec(d); if (!m) return c.end(); try { const [ip] = await r.resolve4(m[1]); const s = net.connect(+m[2], ip, () => { c.write('HTTP/1.1 200 OK\r\n\r\n'); s.pipe(c); c.pipe(s); }); s.on('error', () => c.destroy()); } catch { c.end(); } }); }).listen(8899, '127.0.0.1');
// 2. xcrun -sdk iphonesimulator clang -fobjc-arc -arch arm64 -mios-simulator-version-min=17.0 -dynamiclib -framework Network -framework Foundation -framework WebKit -framework UIKit anuncio.m -o /tmp/anuncio.dylib
// 3. SIMCTL_CHILD_DYLD_INSERT_LIBRARIES=/tmp/anuncio.dylib SIMCTL_CHILD_GEO=4 SIMCTL_CHILD_UNIDAD=ca-app-pub-... SIMCTL_CHILD_SALIDA=/tmp/anuncio.txt xcrun simctl launch <udid> <bundle>
// Bien: "consentimiento: puede 1, estado 2" y "banner ca-app-pub-... respuesta <algo>". "respuesta (null)" es que no ha llegado.
#import <Foundation/Foundation.h>
#import <Network/Network.h>
#import <WebKit/WebKit.h>
#import <UIKit/UIKit.h>
#import <objc/runtime.h>
static void di(NSString *t) { const char *p = getenv("SALIDA"); if (!p) return; FILE *f = fopen(p, "a"); if (f) { fprintf(f, "%s\n", t.UTF8String); fclose(f); } }
static nw_proxy_config_t proxy(void) { return nw_proxy_config_create_http_connect(nw_endpoint_create_host("127.0.0.1", "8899"), nil); }
static NSURLSessionConfiguration *(*vD)(id, SEL), *(*vE)(id, SEL);
static NSURLSessionConfiguration *pon(NSURLSessionConfiguration *c) { c.connectionProxyDictionary = @{@"HTTPSEnable": @1, @"HTTPSProxy": @"127.0.0.1", @"HTTPSPort": @8899}; return c; }
static NSURLSessionConfiguration *nD(id s, SEL c) { return pon(vD(s, c)); }
static NSURLSessionConfiguration *nE(id s, SEL c) { return pon(vE(s, c)); }
@interface Pais : NSObject <NSCopying>
@property(nonatomic, copy) NSArray *testDeviceIdentifiers; @property(nonatomic) NSInteger geography;
@end
@implementation Pais
- (id)copyWithZone:(NSZone *)z { return self; }
@end
static void (*vR)(id, SEL, id, id);
static void nR(id s, SEL c, id p, id h) { id d = [(NSClassFromString(@"UMPDebugSettings") ?: Pais.class) new]; [d setValue:@(atoi(getenv("GEO"))) forKey:@"geography"]; [p setValue:d forKey:@"debugSettings"]; [d setValue:@[@"33BE2250B43518CCDA7DE426D04EE231"] forKey:@"testDeviceIdentifiers"]; [p setValue:d forKey:@"debugSettings"]; di([NSString stringWithFormat:@"consentimiento pedido, pais %s, puesto %@, params %@", getenv("GEO"), [p valueForKeyPath:@"debugSettings.geography"], NSStringFromClass([p class])]);
  void (^o)(NSError *) = [h copy];
  vR(s, c, p, ^(NSError *e) { di([NSString stringWithFormat:@"consentimiento: puede %@, estado %@ (1 hace falta, 2 no hace falta, 3 dado), error %@", [s valueForKey:@"canRequestAds"], [s valueForKey:@"consentStatus"], e.localizedDescription ?: @"no"]); if (o) o(e); }); }
static void (*vU)(id, SEL, id);
static void nU(id s, SEL c, id u) { di([NSString stringWithFormat:@"bloque puesto por la app: %@", u]); vU(s, c, getenv("UNIDAD") ? @(getenv("UNIDAD")) : u); }
static UIView *busca(UIView *v, Class k) { if ([v isKindOfClass:k]) return v; for (UIView *h in v.subviews) { UIView *r = busca(h, k); if (r) return r; } return nil; }
static void mira(int n) {
  Class k = NSClassFromString(@"GADBannerView"); UIView *b = nil;
  for (UIScene *e in UIApplication.sharedApplication.connectedScenes) if ([e isKindOfClass:UIWindowScene.class]) for (UIWindow *w in ((UIWindowScene *)e).windows) if (!b) b = busca(w, k);
  if (!b) { di([NSString stringWithFormat:@"%ds sin banner en pantalla", n]); return; }
  CGRect r = [b convertRect:b.bounds toView:nil]; id i = [b valueForKey:@"responseInfo"]; id red = [[i valueForKey:@"loadedAdNetworkResponseInfo"] valueForKey:@"adNetworkClassName"];
  di([NSString stringWithFormat:@"%ds banner %@ marco %.0f,%.0f %.0fx%.0f respuesta %@ red %@", n, [b valueForKey:@"adUnitID"], r.origin.x, r.origin.y, r.size.width, r.size.height, [i valueForKey:@"responseIdentifier"], red]);
}
__attribute__((constructor)) static void f(void) {
  nw_privacy_context_add_proxy(NW_DEFAULT_PRIVACY_CONTEXT, proxy());
  Method a = class_getClassMethod(NSURLSessionConfiguration.class, @selector(defaultSessionConfiguration)); vD = (void *)method_setImplementation(a, (IMP)nD);
  Method b = class_getClassMethod(NSURLSessionConfiguration.class, @selector(ephemeralSessionConfiguration)); vE = (void *)method_setImplementation(b, (IMP)nE);
  Method m = class_getInstanceMethod(NSClassFromString(@"UMPConsentInformation"), NSSelectorFromString(@"requestConsentInfoUpdateWithParameters:completionHandler:"));
  if (m && getenv("GEO")) vR = (void *)method_setImplementation(m, (IMP)nR); else di(@"sin UMP");
  Method u = class_getInstanceMethod(NSClassFromString(@"GADBannerView"), NSSelectorFromString(@"setAdUnitID:"));
  if (u) vU = (void *)method_setImplementation(u, (IMP)nU); else di(@"sin GADBannerView");
  dispatch_async(dispatch_get_main_queue(), ^{ WKWebsiteDataStore.defaultDataStore.proxyConfigurations = @[proxy()]; });
  for (int n = 6; n <= 24; n += 6) dispatch_after(dispatch_time(DISPATCH_TIME_NOW, n * 1e9), dispatch_get_main_queue(), ^{ mira(n); });
}
