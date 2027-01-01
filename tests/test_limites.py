from normativa_financiera_rag.limites import Limite


def test_deja_de_aceptar_y_se_recupera_con_el_tiempo():
    hora = [0.0]
    limite = Limite(cuantos=2, segundos=60, reloj=lambda: hora[0])
    assert [limite.permitir("ana") for _ in range(3)] == [True, True, False]
    assert limite.permitir("beto")  # cada persona tiene su cuenta

    hora[0] = 60
    assert limite.permitir("ana")
    assert "beto" not in limite.pedidos  # no acumula gente que ya se fue
