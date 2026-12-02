import ctypes
import json

from aster_core.pdf_vector_geometry import extract_pdfium_vector_page


class FakeMatrix:
    def __init__(self, values=(1.0, 0.0, 0.0, 1.0, 100.0, 200.0)):
        self.values = values

    def on_point(self, x, y):
        a, b, c, d, e, f = self.values
        return a*x + c*y + e, b*x + d*y + f

    def get(self):
        return self.values


class FakePathObject:
    type = 2

    def __init__(self, segments, matrix=None, container=None):
        self.segments = segments
        self.matrix = matrix or FakeMatrix()
        self.container = container

    def get_matrix(self):
        return self.matrix

    def get_bounds(self):
        return (0.0, 0.0, 10.0, 10.0)


class FakePage:
    def __init__(self, objects):
        self.objects = objects

    def get_objects(self):
        return iter(self.objects)


class FakeRaw:
    FPDF_PAGEOBJ_PATH = 2
    FPDF_SEGMENT_MOVETO = 2
    FPDF_SEGMENT_LINETO = 0
    FPDF_SEGMENT_BEZIERTO = 1

    @staticmethod
    def FPDFPath_CountSegments(obj):
        return len(obj.segments)

    @staticmethod
    def FPDFPath_GetPathSegment(obj, index):
        return obj.segments[index]

    @staticmethod
    def FPDFPathSegment_GetPoint(segment, x_ptr, y_ptr):
        x, y = segment[1]
        ctypes.cast(x_ptr, ctypes.POINTER(ctypes.c_float))[0] = x
        ctypes.cast(y_ptr, ctypes.POINTER(ctypes.c_float))[0] = y
        return 1

    @staticmethod
    def FPDFPathSegment_GetType(segment):
        return segment[0]

    @staticmethod
    def FPDFPathSegment_GetClose(segment):
        return int(segment[2])


class FakePdfium:
    raw = FakeRaw


def test_pdf_vector_rectangle_is_transformed_and_keeps_closed_subpath(tmp_path):
    obj = FakePathObject([
        (2, (0, 0), False),
        (0, (10, 0), False),
        (0, (10, 5), False),
        (0, (0, 5), False),
        (0, (0, 0), True),
    ])
    output = tmp_path / "page-vectors.json"
    result = extract_pdfium_vector_page(FakePage([obj]), FakePdfium, output, page_number=1)
    stored = json.loads(output.read_text(encoding="utf-8"))
    assert result["status"] == "extracted"
    assert stored["path_object_count"] == 1
    assert stored["subpath_count"] == 1
    path = stored["paths"][0]
    assert path["closed"] is True
    assert path["points_page_pt"][0] == [100.0, 200.0]
    assert path["points_page_pt"][-1] == path["points_page_pt"][0]
    assert path["coordinate_space"] == "pdf_page_points_origin_bottom_left"


def test_pdf_vector_cubic_bezier_is_flattened_with_bounded_subdivisions(tmp_path):
    obj = FakePathObject([
        (2, (0, 0), False),
        (1, (0, 10), False),
        (1, (10, 10), False),
        (1, (10, 0), False),
    ])
    result = extract_pdfium_vector_page(
        FakePage([obj]), FakePdfium, tmp_path / "curve.json",
        page_number=2, bezier_subdivisions=6
    )
    path = result["paths"][0]
    assert result["segment_count"] == 4
    assert len(path["points_page_pt"]) == 7
    assert path["points_page_pt"][-1] == [110.0, 200.0]
    assert result["status"] == "extracted"


def test_pdf_vector_path_object_limit_stops_without_exceeding_cap(tmp_path):
    objects = [FakePathObject([(2, (0, 0), False), (0, (1, 1), False)]) for _ in range(3)]
    result = extract_pdfium_vector_page(
        FakePage(objects), FakePdfium, tmp_path / "limited.json",
        page_number=3, max_path_objects=2
    )
    assert result["status"] == "partial_path_object_limit"
    assert result["path_object_count"] == 3
    assert result["subpath_count"] == 2
    assert len(result["warnings"]) == 1


def test_pdf_vector_extraction_is_fail_closed_when_raw_api_unavailable(tmp_path):
    class UnsupportedPdfium:
        class raw:
            FPDF_PAGEOBJ_PATH = 2

    result = extract_pdfium_vector_page(
        FakePage([]), UnsupportedPdfium, tmp_path / "unsupported.json",
        page_number=4
    )
    assert result["status"] == "unsupported_pdfium_api"
    assert result["paths"] == []



def test_nested_form_xobject_transforms_are_composed_into_page_coordinates(tmp_path):
    parent = FakePathObject([], matrix=FakeMatrix((2.0, 0.0, 0.0, 2.0, 100.0, 200.0)))
    child = FakePathObject(
        [(2, (1, 2), False), (0, (2, 2), False)],
        matrix=FakeMatrix((1.0, 0.0, 0.0, 1.0, 10.0, 20.0)),
        container=parent,
    )
    result = extract_pdfium_vector_page(FakePage([child]), FakePdfium, tmp_path / "nested.json", page_number=5)
    points = result["paths"][0]["points_page_pt"]
    assert points == [[122.0, 244.0], [124.0, 244.0]]
    assert result["paths"][0]["source_transform"] == [2.0, 0.0, 0.0, 2.0, 120.0, 240.0]
