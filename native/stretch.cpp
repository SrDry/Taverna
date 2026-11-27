#define NOMINMAX
#define PY_SSIZE_T_CLEAN
#include <Python.h>

#include <cmath>
#include <cstring>
#include <limits>
#include <memory>

#include "signalsmith-stretch.h"

using Stretch = signalsmith::stretch::SignalsmithStretch<float>;
constexpr auto capsule_name = "taverna.Stretch";

static Stretch* instance(PyObject* object) {
    return static_cast<Stretch*>(PyCapsule_GetPointer(object, capsule_name));
}

static void destroy(PyObject* object) {
    delete instance(object);
}

static PyObject* create(PyObject*, PyObject* args) {
    int rate;
    if (!PyArg_ParseTuple(args, "i", &rate)) return nullptr;
    if (rate < 8000 || rate > 384000) {
        PyErr_SetString(PyExc_ValueError, "Unsupported sample rate");
        return nullptr;
    }
    try {
        auto stretch = std::make_unique<Stretch>(123456L);
        stretch->configure(1, int(rate * .055), int(rate * .012), true);
        auto* result = PyCapsule_New(stretch.get(), capsule_name, destroy);
        if (result) stretch.release();
        return result;
    } catch (...) {
        PyErr_SetString(PyExc_RuntimeError, "Could not initialize the pitch shifter");
        return nullptr;
    }
}

static PyObject* configure(PyObject*, PyObject* args) {
    PyObject* capsule;
    float pitch, formants;
    if (!PyArg_ParseTuple(args, "Off", &capsule, &pitch, &formants)) return nullptr;
    auto* stretch = instance(capsule);
    if (!stretch) return nullptr;
    if (!std::isfinite(pitch) || !std::isfinite(formants) || std::abs(pitch) > 12 || std::abs(formants) > 12) {
        PyErr_SetString(PyExc_ValueError, "Unsupported pitch or formant adjustment");
        return nullptr;
    }
    stretch->setTransposeSemitones(pitch);
    stretch->setFormantSemitones(formants, true);
    Py_RETURN_NONE;
}

static PyObject* latency(PyObject*, PyObject* capsule) {
    auto* stretch = instance(capsule);
    if (!stretch) return nullptr;
    return PyLong_FromLong(stretch->inputLatency() + stretch->outputLatency());
}

static PyObject* process(PyObject*, PyObject* args) {
    PyObject *capsule, *source, *destination;
    if (!PyArg_ParseTuple(args, "OOO", &capsule, &source, &destination)) return nullptr;
    auto* stretch = instance(capsule);
    if (!stretch) return nullptr;
    Py_buffer input{}, output{};
    if (PyObject_GetBuffer(source, &input, PyBUF_CONTIG_RO | PyBUF_FORMAT) < 0) return nullptr;
    if (PyObject_GetBuffer(destination, &output, PyBUF_CONTIG | PyBUF_FORMAT) < 0) {
        PyBuffer_Release(&input);
        return nullptr;
    }
    const bool valid = input.len == output.len && input.len / sizeof(float) <= std::numeric_limits<int>::max()
        && std::strcmp(input.format, "f") == 0 && std::strcmp(output.format, "f") == 0;
    bool processed = false;
    if (valid) {
        const float* in[] = {static_cast<const float*>(input.buf)};
        float* out[] = {static_cast<float*>(output.buf)};
        int samples = static_cast<int>(input.len / sizeof(float));
        try {
            // The Python owner confines each instance to a single audio callback.
            stretch->process(in, samples, out, samples);
            processed = true;
        } catch (...) {
            PyErr_SetString(PyExc_RuntimeError, "Pitch processing failed");
        }
    } else {
        PyErr_SetString(PyExc_ValueError, "Expected equal-size contiguous float32 buffers");
    }
    PyBuffer_Release(&output);
    PyBuffer_Release(&input);
    if (!processed) return nullptr;
    Py_RETURN_NONE;
}

static PyMethodDef methods[] = {
    {"create", create, METH_VARARGS, nullptr},
    {"configure", configure, METH_VARARGS, nullptr},
    {"latency", latency, METH_O, nullptr},
    {"process", process, METH_VARARGS, nullptr},
    {nullptr, nullptr, 0, nullptr},
};

static PyModuleDef module = {PyModuleDef_HEAD_INIT, "_stretch", nullptr, -1, methods};

PyMODINIT_FUNC PyInit__stretch() {
    return PyModule_Create(&module);
}
