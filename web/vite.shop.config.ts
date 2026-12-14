import { fileURLToPath } from "node:url";
import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
const root=fileURLToPath(new URL("../",import.meta.url));
export default defineConfig(({mode})=>{
 const env=loadEnv(mode,root,"");
 const allowedHosts=(env.BOOKSTORE_VITE_ALLOWED_HOSTS||"localhost,127.0.0.1").split(",").map(x=>x.trim()).filter(Boolean);
 return {envDir:root,plugins:[react()],build:{outDir:"dist-shop",emptyOutDir:true,rollupOptions:{input:fileURLToPath(new URL("./storefront.html",import.meta.url))}},server:{host:env.BOOKSTORE_SHOP_VITE_HOST||"127.0.0.1",port:Number(env.BOOKSTORE_SHOP_VITE_PORT||80),strictPort:(env.BOOKSTORE_SHOP_VITE_STRICT_PORT||"true").toLowerCase()!=="false",allowedHosts,proxy:{"/api":{target:env.BOOKSTORE_API_TARGET||"http://127.0.0.1:8000",changeOrigin:false}}}};
});
