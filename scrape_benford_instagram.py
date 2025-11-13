import asyncio
import csv
import random
import re  # <--- AÑADE ESTA LÍNEA
from getpass import getpass
from playwright.async_api import async_playwright

# ---------------- CONFIGURACIÓN ----------------
LIMIT_FOLLOWERS = float('inf')  # sin límite
OUTPUT_FILE = "seguidores_benford.csv"


async def login_instagram(page, username, password):
    """Inicia sesión en Instagram."""
    print("[INFO] Iniciando sesión...")
    await page.goto("https://www.instagram.com/accounts/login/", timeout=60000)
    await page.wait_for_selector("input[name='username']")

    await page.fill("input[name='username']", username)
    await page.fill("input[name='password']", password)
    await page.click("button[type='submit']")

    await asyncio.sleep(5)
    url = page.url
    if "login" in url:
        print("[ERROR] Login fallido. Revisa tu usuario o contraseña.")
        return False
    print("[INFO] Sesión iniciada correctamente.")
    return True


async def get_followers_usernames(page, target_username, limit=20):
    """Obtiene los nombres de usuario que siguen a una cuenta (Seguidores)."""
    print(f"[INFO] Abriendo perfil de @{target_username}...")
    await page.goto(f"https://www.instagram.com/{target_username}/", wait_until="domcontentloaded")
    await asyncio.sleep(5)

    # Verificar si la cuenta es privada
    html = await page.content()
    if "esta cuenta es privada" in html.lower() or "this account is private" in html.lower():
        print(f"[WARN] La cuenta @{target_username} es privada. No puedes ver sus seguidores si no te siguen.")
        return []

    print("[INFO] Buscando botón de 'Seguidores'...")
    try:
        # Buscar enlace de seguidores mediante el href
        await page.wait_for_selector("a[href*='followers'], a[href*='following']", timeout=15000)
        links = await page.query_selector_all("a[href*='followers'], a[href*='following']")

        followers_link = None
        for link in links:
            href = await link.get_attribute("href")
            if "followers" in href:
                followers_link = link
                break

        if not followers_link:
            print("[ERROR] No se encontró el enlace de 'Seguidores'. (¿Quizás es una cuenta privada que no sigues?)")
            await page.screenshot(path="debug_error_followers.png")
            return []

        # Clic en el enlace de seguidores
        await followers_link.click()
        await asyncio.sleep(4)

        # Esperar el diálogo de seguidores
        await page.wait_for_selector("div[role='dialog']", timeout=15000)
        dialog = await page.query_selector("div[role='dialog']")
        
        if not dialog:
            print("[ERROR] No se encontró el diálogo emergente.")
            return []

        print("[INFO] Lista de 'Seguidores' detectada.")

        usernames = set()
        patience_counter = 0
        last_user_count = 0
        
        # Mantenemos la paciencia alta (25) por si acaso
        patience_limit = 25 

        while len(usernames) < limit:
            links = await dialog.query_selector_all("a[role='link']")

            if not links or len(links) == 0:
                print("[WARN] No se encontraron enlaces de usuario. El selector puede haber cambiado.")
                break

            # 1. Procesar los enlaces encontrados
            for link_el in links:
                if len(usernames) >= limit:
                    break
                try:
                    name = await link_el.inner_text()
                    href = await link_el.get_attribute("href")
                    
                    # --- INICIO DEL CAMBIO IMPORTANTE ---
                    # Filtro más simple: Si tiene nombre y un href válido que no sea un tag o explore, añadir.
                    if name.strip() and href and href != "/" and not name.strip().startswith("#") and "explore" not in href and "legal" not in href:
                        if name.strip() not in usernames:
                            usernames.add(name.strip())
                    # --- FIN DEL CAMBIO IMPORTANTE ---

                except Exception:
                    continue
            
            if len(usernames) >= limit:
                break

            print(f"[INFO] Procesando... {len(usernames)}/{limit} usuarios encontrados.")

            # 2. Nueva Lógica de Paciencia
            if len(usernames) == last_user_count:
                patience_counter += 1
                print(f"[INFO] Scroll sin cambios. Paciencia: {patience_counter}/{patience_limit}")
                if patience_counter >= patience_limit: 
                    print("[INFO] Se llegó al final de la lista de seguidores (o el scroll se detuvo).")
                    break
            else:
                patience_counter = 0  # Resetear paciencia
            
            last_user_count = len(usernames)

            # 3. Nuevo Método de Scroll
            try:
                last_element_found = links[-1]
                await last_element_found.scroll_into_view_if_needed()
            except Exception as e:
                print(f"[WARN] No se pudo hacer scroll al último elemento: {e}")
                break # Salir si no se puede scrollear

            await asyncio.sleep(5.0) # Mantenemos la espera larga
        
        # --- FIN DE LA NUEVA LÓGICA DE SCROLL ---

        print(f"[INFO] Se obtuvieron {len(usernames)} usuarios.")
        
        final_list = list(usernames)
        
        if limit == float('inf'):
            return final_list 
        else:
            return final_list[:limit] 

    except Exception as e:
        print(f"[ERROR] Falló al abrir la lista de seguidores: {e}")
        await page.screenshot(path="debug_error_followers.png")
        return []

async def get_follower_count(page, username):
    """Obtiene el número de seguidores de una cuenta."""
    try:
        await page.goto(f"https://www.instagram.com/{username}/", wait_until="domcontentloaded")
        text = "" # Variable para guardar el número
        
        # --- MÉTODO 1: Intentar el selector estricto (para perfiles normales) ---
        try:
            follower_selector = f"a[href='/{username}/followers/']"
            # Un timeout más corto (7 segundos)
            await page.wait_for_selector(follower_selector, timeout=7000) 
            
            follower_link = await page.query_selector(follower_selector)
            if follower_link:
                # Intentar 1: <span> con 'title' (el más fiable)
                span_inside = await follower_link.query_selector("span[title]")
                if span_inside:
                    title = await span_inside.get_attribute("title")
                    text = title.replace(',', '').replace('.', '')
                
                # Intentar 2: El texto del enlace
                if not text:
                    full_text = await follower_link.inner_text() 
                    text = full_text.split()[0]
        
        except Exception as e:
            # El selector estricto falló. No es un error, es un perfil diferente.
            print(f"[INFO] @{username}: Selector de enlace falló (posiblemente 0 posts). Usando fallback.")

        # --- MÉTODO 2: Fallback (para perfiles con 0 posts o privados) ---
        if not text:
            all_text = await page.inner_text('main')
            # Buscar "X seguidores" en cualquier parte del 'main'
            match = re.search(r'([\d,\.]+[km]?)\s+seguidores', all_text.lower())
            if match:
                text = match.group(1) # "1.2k" o "952"
            else:
                # Fallback final: buscar cualquier <span> con un 'title' numérico
                spans = await page.query_selector_all("main span[title]")
                for span in spans:
                    title = await span.get_attribute("title")
                    if title and title.replace(',', '').replace('.', '').isdigit():
                        text = title.replace(',', '').replace('.', '')
                        break # Encontramos uno
        
        if not text:
            # Si llegamos aquí, es un perfil privado o un error real
            html = await page.content()
            if "esta cuenta es privada" in html.lower() or "this account is private" in html.lower():
                 print(f"[INFO] @{username} es una cuenta privada. Se asigna 0.")
                 return 0
            
            print(f"[WARN] No se pudo encontrar el número de seguidores para @{username} (público). Se asigna 0.")
            await page.screenshot(path=f"debug_error_{username}.png") # Saca foto del error
            return 0

        # --- Procesar el texto ---
        text_clean = text.lower().strip().replace(',', '.')
        if 'k' in text_clean:
            num = text_clean.replace('k', '')
            return int(float(num) * 1000)
        if 'm' in text_clean:
            num = text_clean.replace('m', '')
            return int(float(num) * 1000000)
        
        count = ''.join(filter(str.isdigit, text_clean))
        if count:
            return int(count)
        else:
            return 0

    except Exception as e:
        # Captura errores de navegación (ej. la página no carga)
        print(f"[ERROR] Fallo catastrófico al obtener seguidores de @{username}: {e}")
        return 0


async def main():
    target_username = input("Ingresa el nombre del usuario objetivo: ").strip()
    your_username = input("Tu usuario de Instagram: ").strip()
    your_password = getpass("Contraseña (no se mostrará): ")

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False, slow_mo=50)
        page = await browser.new_page()
        success = await login_instagram(page, your_username, your_password)
        if not success:
            return

        followers = await get_followers_usernames(page, target_username, limit=LIMIT_FOLLOWERS)
        if not followers:
            print("[WARN] No se obtuvo ninguna cuenta para analizar.")
            await browser.close()
            return

        results = []
        print(f"\n[INFO] --- Iniciando extracción de {len(followers)} perfiles ---")
        print("[INFO] Esto será lento para evitar bloqueos. (10–25 seg por usuario)")

        for i, user in enumerate(followers):
            print(f"[INFO] Obteniendo ({i+1}/{len(followers)}): @{user}...")
            count = await get_follower_count(page, user)
            results.append({"usuario": user, "seguidores": count})
            print(f"   → {count} seguidores")

            # Pausa aleatoria para evitar detección
            if i < len(followers) - 1:
                delay = random.uniform(10, 25)
                print(f"[INFO] Pausa de {delay:.1f} segundos...")
                await asyncio.sleep(delay)

        # Guardar CSV
        with open(OUTPUT_FILE, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=["usuario", "seguidores"])
            writer.writeheader()
            writer.writerows(results)

        print(f"\n✅ Datos guardados en: {OUTPUT_FILE}")
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
