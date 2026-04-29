import secrets  # Biblioteca para aleatoriedade "segura" (não usa random)

# Lista fixa com as dezenas disponíveis para o sorteio
dezenas = [
    39, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57,
    61, 62, 63, 65, 66, 67, 68, 70, 71, 72, 73, 74, 75, 78, 79,
    81, 82, 83, 84, 85, 86, 87, 88, 89, 90, 91, 92, 94, 95, 96,
    97, 98, 99
]

# Sorteia exatamente 1 elemento da lista 'dezenas'
# (retorna o próprio número escolhido)
sorteada = secrets.choice(dezenas)

# Mostra o resultado para o usuário no terminal
print(f"Dezena sorteada: {sorteada}")
