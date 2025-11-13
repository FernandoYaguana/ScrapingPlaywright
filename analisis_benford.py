import pandas as pd
import matplotlib.pyplot as plt
import math
from collections import Counter

# -----------------------------------------------
# FUNCIONES BENFORD
# -----------------------------------------------

def benford_distribution():
    """Distribución teórica de Benford para los dígitos 1–9."""
    return {d: math.log10(1 + 1/d) for d in range(1, 10)}

def extract_first_digits(numbers):
    """Extrae el primer dígito significativo de una lista de números."""
    first_digits = []
    for n in numbers:
        if n > 0:
            first_digit = int(str(n).lstrip("0")[0])
            first_digits.append(first_digit)
    return first_digits

def analyze_benford(data):
    """Analiza cuán cerca está la distribución de Benford."""
    first_digits = extract_first_digits(data)
    total = len(first_digits)
    counts = Counter(first_digits)

    observed = {d: counts[d] / total for d in range(1, 10)}
    expected = benford_distribution()

    return observed, expected

# -----------------------------------------------
# ANÁLISIS PRINCIPAL
# -----------------------------------------------

def main():
    print("📊 Análisis de la Ley de Benford sobre los seguidores")
    
    # Leer archivo CSV
    try:
        df = pd.read_csv("seguidores_benford.csv")
    except FileNotFoundError:
        print("❌ No se encontró el archivo 'seguidores_benford.csv'. Asegúrate de ejecutar primero el scraper.")
        return

    # Extraer números de seguidores
    seguidores = df["seguidores"].dropna().astype(int).tolist()
    if not seguidores:
        print("❌ No hay datos válidos de seguidores.")
        return

    # Calcular observados y esperados
    observed, expected = analyze_benford(seguidores)

    # Mostrar resultados
    print("\nDígito | Observado | Esperado (Benford)")
    print("---------------------------------------")
    for d in range(1, 10):
        print(f"{d:^6} | {observed[d]:.3f}     | {expected[d]:.3f}")

    # Graficar
    plt.figure(figsize=(8, 5))
    plt.bar(observed.keys(), observed.values(), label="Observado", alpha=0.7)
    plt.plot(expected.keys(), expected.values(), 'ro-', label="Esperado (Benford)")
    plt.xlabel("Primer dígito")
    plt.ylabel("Proporción")
    plt.title("Comparación con la Ley de Benford")
    plt.legend()
    plt.grid(alpha=0.3)
    plt.tight_layout()
    plt.show()

    # Calcular desviación total (simple métrica)
    error_total = sum(abs(observed[d] - expected[d]) for d in range(1, 10))
    print(f"\n📈 Desviación total respecto a Benford: {error_total:.3f}")

    if error_total < 0.05:
        print("✅ Los datos siguen muy de cerca la Ley de Benford (actividad humana realista).")
    elif error_total < 0.15:
        print("⚠️ Ligera desviación: podría haber mezcla de cuentas reales y automatizadas.")
    else:
        print("🚨 Alta desviación: posible actividad artificial (bots o comportamiento no natural).")

if __name__ == "__main__":
    main()
