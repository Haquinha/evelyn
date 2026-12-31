import chess

class Xadrez:
    def __init__(self):
        self.board = chess.Board()
        self.historico = []

    def tabuleiro(self):
        return str(self.board)

    def movimentos_legais(self):
        return [m.uci() for m in self.board.legal_moves]

    def jogar(self, movimento):
        try:
            jogada = chess.Move.from_uci(movimento.lower())
        except ValueError:
            return False, "Formato inválido."

        if jogada not in self.board.legal_moves:
            return False, "Movimento ilegal."

        self.historico.append(self.board.fen())
        self.board.push(jogada)
        return True, self.estado()

    def desfazer(self):
        if not self.historico:
            return False
        self.board.set_fen(self.historico.pop())
        return True

    def estado(self):
        if self.board.is_checkmate():
            return "Xeque-mate!"
        if self.board.is_stalemate():
            return "Empate por afogamento."
        if self.board.is_check():
            return "Xeque!"
        if self.board.is_game_over():
            return "Partida encerrada."
        return "Partida em andamento."

    def fen(self):
        return self.board.fen()
