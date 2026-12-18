
from unittest.mock import Mock

from src.monitoring.file_watcher import DataQualityFileWatcher


def criar_arquivos_entrada(input_dir):
    input_dir.mkdir(parents=True, exist_ok=True)

    (input_dir / "clientes.csv").write_text(
        "id_cliente,nome\n1,Ana\n",
        encoding="utf-8",
    )

    (input_dir / "pedidos.csv").write_text(
        "id_pedido,id_cliente\n1,1\n",
        encoding="utf-8",
    )


def criar_watcher(input_dir, callback):
    watcher = DataQualityFileWatcher(
        input_dir=input_dir,
        execution_callback=callback,
        debounce_seconds=0.1,
        stability_checks=2,
        stability_interval=0.01,
    )

    return watcher


def test_arquivos_obrigatorios_ausentes_nao_executam_pipeline(
    tmp_path,
):
    callback = Mock()

    watcher = criar_watcher(tmp_path, callback)

    watcher._process_batch()

    callback.assert_not_called()


def test_processamento_automatico_e_executado(
    tmp_path,
    monkeypatch,
):
    criar_arquivos_entrada(tmp_path)

    callback = Mock()

    watcher = criar_watcher(tmp_path, callback)

    monkeypatch.setattr(
        watcher,
        "_wait_until_stable",
        lambda: True,
    )

    watcher._process_batch()

    callback.assert_called_once()

    assert watcher.last_processed_signature is not None


def test_mesmo_conjunto_nao_e_processado_duas_vezes(
    tmp_path,
    monkeypatch,
):
    criar_arquivos_entrada(tmp_path)

    callback = Mock()

    watcher = criar_watcher(tmp_path, callback)

    monkeypatch.setattr(
        watcher,
        "_wait_until_stable",
        lambda: True,
    )

    watcher._process_batch()
    watcher._process_batch()

    callback.assert_called_once()


def test_arquivo_alterado_permite_novo_processamento(
    tmp_path,
    monkeypatch,
):
    criar_arquivos_entrada(tmp_path)

    callback = Mock()

    watcher = criar_watcher(tmp_path, callback)

    monkeypatch.setattr(
        watcher,
        "_wait_until_stable",
        lambda: True,
    )

    watcher._process_batch()

    (tmp_path / "pedidos.csv").write_text(
        "id_pedido,id_cliente\n1,1\n2,1\n",
        encoding="utf-8",
    )

    watcher._process_batch()

    assert callback.call_count == 2


def test_falha_na_execucao_permite_tentar_novamente(
    tmp_path,
    monkeypatch,
):
    criar_arquivos_entrada(tmp_path)

    callback = Mock(
        side_effect=[
            RuntimeError("Falha simulada"),
            None,
        ]
    )

    watcher = criar_watcher(tmp_path, callback)

    monkeypatch.setattr(
        watcher,
        "_wait_until_stable",
        lambda: True,
    )

    watcher._process_batch()
    watcher._process_batch()

    assert callback.call_count == 2

    assert watcher.last_processed_signature is not None
