import secrets

# Conjuntos de números a serem excluídos
excluded = {5, 21, 24, 29, 32, 44, 45, 53, 54}

# Gerar número aleatório de 00 a 99, excluindo os especificados
def generate_random_number():
    pool = [i for i in range(100) if i not in excluded]
    number = secrets.choice(pool)
    # Imprimir com dois dígitos, adicionando zero à esquerda se necessário
    print(f"{number:02d}")

if __name__ == "__main__":
    generate_random_number()
