import secrets

# Gerar 15 números aleatórios e únicos de 1 a 25 usando o módulo secrets

def generate_unique_random_numbers():
    secure_rand = secrets.SystemRandom()
    # Seleciona 15 números únicos de 1 a 25
    random_numbers = secure_rand.sample(range(1, 26), 15)
    
    # Ordenar os números
    random_numbers.sort()
    
    # Imprimir os números
    print("Números gerados (ordenados):", random_numbers)

# Executar a função
generate_unique_random_numbers()

# Utilizamos secrets.SystemRandom() para obter números verdadeiramente aleatórios
# em vez do gerador pseudorrandômico padrão do módulo random.
# O método sample() de SystemRandom garante que a seleção seja feita
# com base em entropia do sistema operacional, aumentando a segurança.

# Diferença principal:
# - random.sample(): usa algoritmo determinístico, previsível se a seed for conhecida.
# - secrets.SystemRandom().sample(): usa verdadeira aleatoriedade do sistema,
#   adequado para casos onde não se deseja previsibilidade (tokens, sorteios).
# Este código gera 15 números aleatórios e únicos entre 1 e 25, ordena-os e os imprime.
# O uso de secrets.SystemRandom garante que os números sejam gerados de forma segura e aleatória.