# Dashboard de Picking y Despacho (Supabase)

Dashboard web conectado a Supabase (`dokzdfwyespxwraqqylf`) para visualizar el resumen operativo y detalle de pedidos programados equivalente a `Resumen.csv`.

## Conexiones en Supabase

El proyecto consulta las siguientes vistas con `security_invoker = true` sobre `tabla_pedidos`, `tabla_ruta` y `tabla_picking`:
- `public.v_resumen_status_tipo`: Totales por `STATUS` y `TIPO DES.`
- `public.v_resumen_et_fecha`: Totales por `STATUS`, `TIPO DES.`, `ET` y `F.CARGA`
- `public.v_resumen_planilla`: Totales por `STATUS`, `TIPO DES.`, `ET`, `F.CARGA` y `PLANILLA`
- `public.v_pedidos_completo`: Detalle completo cruzado por `factura_sap = emb` con cálculo de `status`

## Qué se requiere para ejecutarlo

1. **Python 3.10+** (no requiere instalar paquetes externos con `pip` ni Node.js).
2. **Llave de servidor (`service_role`):**
   - Copia `.env.example` a `.env`.
   - En el Dashboard de Supabase (`Project Settings -> API -> service_role`), copia la llave `service_role` y pégala en `SUPABASE_SERVICE_ROLE_KEY` dentro de `.env`.
   - *(Nunca subas `.env` a Git; ya está incluido en `.gitignore`.)*
3. **Ejecutar el servidor local:**
   ```powershell
   python server.py
   ```
   Luego abre `http://127.0.0.1:8080` en tu navegador.

## Conectar a GitHub (opcional)

```powershell
git remote add origin https://github.com/TU_USUARIO/dashboard-picking.git
git branch -M main
git push -u origin main
```
