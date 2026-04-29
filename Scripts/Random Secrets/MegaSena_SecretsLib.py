import secrets  # Biblioteca para aleatoriedade "segura" (não usa random)

# Sorteia 6 dezenas únicas no intervalo de 1 a 60 (sem repetição)
dezenas_sorteadas = secrets.SystemRandom().sample(range(1, 61), 6)

# (Opcional) Ordena só para ficar mais legível na tela
dezenas_sorteadas.sort()

# Mostra o resultado para o usuário no terminal
print(",".join(map(str, dezenas_sorteadas)))