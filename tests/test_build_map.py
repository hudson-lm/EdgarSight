import numpy as np

from finrag.viz.build_map import parse_vector


def test_parse_vector():
    vector = parse_vector("[0.5,-0.25,1]")
    assert vector.dtype == np.float32
    assert vector.tolist() == [0.5, -0.25, 1.0]