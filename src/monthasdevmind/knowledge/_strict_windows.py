"""Handle-relative, read-only NTFS operations for the strict source path."""

import ctypes as ct
import re
import struct
from ctypes import wintypes as wt


class _UnicodeString(ct.Structure):
    _fields_ = [
        ("length", wt.USHORT),
        ("maximum_length", wt.USHORT),
        ("buffer", ct.c_void_p),
    ]


class _ObjectAttributes(ct.Structure):
    _fields_ = [
        ("length", wt.ULONG),
        ("root", wt.HANDLE),
        ("name", ct.POINTER(_UnicodeString)),
        ("attributes", wt.ULONG),
        ("security", ct.c_void_p),
        ("quality", ct.c_void_p),
    ]


class _IoStatus(ct.Structure):
    _fields_ = [("status", ct.c_void_p), ("information", ct.c_size_t)]


def _bind(dll, name, result, *parameters):
    func = getattr(dll, name)
    func.restype = result
    func.argtypes = parameters
    return func


class _Windows:
    def __init__(self):
        kernel = ct.WinDLL("kernel32", use_last_error=True)
        ntdll = ct.WinDLL("ntdll")
        ptr = ct.c_void_p
        ulong = wt.ULONG
        handle = wt.HANDLE
        self._open = _bind(
            ntdll,
            "NtOpenFile",
            ct.c_int32,
            ct.POINTER(handle),
            ulong,
            ct.POINTER(_ObjectAttributes),
            ct.POINTER(_IoStatus),
            ulong,
            ulong,
        )
        self._query = _bind(
            ntdll,
            "NtQueryDirectoryFile",
            ct.c_int32,
            handle,
            handle,
            ptr,
            ptr,
            ct.POINTER(_IoStatus),
            ptr,
            ulong,
            ulong,
            ct.c_ubyte,
            ptr,
            ct.c_ubyte,
        )
        self._info = _bind(
            kernel,
            "GetFileInformationByHandleEx",
            wt.BOOL,
            handle,
            ct.c_int,
            ptr,
            wt.DWORD,
        )
        self._volume = _bind(
            kernel,
            "GetVolumeInformationByHandleW",
            wt.BOOL,
            handle,
            wt.LPWSTR,
            wt.DWORD,
            ptr,
            ptr,
            ptr,
            wt.LPWSTR,
            wt.DWORD,
        )
        self._type = _bind(kernel, "GetFileType", wt.DWORD, handle)
        self._device = _bind(
            kernel,
            "QueryDosDeviceW",
            wt.DWORD,
            wt.LPCWSTR,
            wt.LPWSTR,
            wt.DWORD,
        )
        self._read = _bind(
            kernel,
            "ReadFile",
            wt.BOOL,
            handle,
            ptr,
            wt.DWORD,
            ct.POINTER(wt.DWORD),
            ptr,
        )
        self.close = _bind(kernel, "CloseHandle", wt.BOOL, handle)

    def _open_name(self, parent, name, *, directory=None, data=False):
        encoded = name.encode("utf-16-le")
        buffer = ct.create_string_buffer(encoded)
        string = _UnicodeString(len(encoded), len(encoded), ct.addressof(buffer))
        # OBJ_DONT_REPARSE, without case-insensitive lookup or backup intent.
        attributes = _ObjectAttributes(
            ct.sizeof(_ObjectAttributes),
            parent,
            ct.pointer(string),
            0x1000,
            None,
            None,
        )
        output = wt.HANDLE()
        flags = 0x00200020  # FILE_OPEN_REPARSE_POINT | FILE_SYNCHRONOUS_IO_NONALERT
        if directory is not True:
            flags |= (
                0x00400000  # FILE_OPEN_NO_RECALL; incompatible with DIRECTORY_FILE.
            )
        if directory is not None:
            flags |= 1 if directory else 0x40
        access = 0x100080  # SYNCHRONIZE | FILE_READ_ATTRIBUTES
        if directory or data:
            access |= 1  # FILE_LIST_DIRECTORY or FILE_READ_DATA
        if directory:
            access |= 0x20  # FILE_TRAVERSE
        status = (
            self._open(
                ct.byref(output),
                access,
                ct.byref(attributes),
                ct.byref(_IoStatus()),
                3 if not data else 1,
                flags,  # Never share DELETE.
            )
            & 0xFFFFFFFF
        )
        if status == 0xC0000034:  # STATUS_OBJECT_NAME_NOT_FOUND
            raise FileNotFoundError()
        if status == 0xC0000022:  # STATUS_ACCESS_DENIED
            raise PermissionError()
        if status or not output.value:
            raise OSError()
        return output.value

    def _device_name(self, anchor):
        if not re.fullmatch(r"[A-Za-z]:\\", anchor):
            raise OSError()
        output = ct.create_unicode_buffer(1024)
        if not self._device(anchor[:2], output, len(output)):
            raise OSError()
        if not re.fullmatch(r"\\Device\\HarddiskVolume[0-9]+", output.value):
            raise OSError()
        return output.value

    def anchor(self, path):
        name = self._device_name(path.anchor)
        fd = self._open_name(None, name + "\\", directory=True)
        try:
            fs = ct.create_unicode_buffer(32)
            if (
                not self._volume(fd, None, 0, None, None, None, fs, len(fs))
                or fs.value != "NTFS"
                or self._device_name(path.anchor) != name
            ):
                raise OSError()
        except BaseException:
            self.close(fd)
            raise
        return fd

    def child(self, parent, name, *, directory=None, data=False):
        return self._open_name(parent, name, directory=directory, data=data)

    def _get(self, fd, kind, layout):
        data = ct.create_string_buffer(struct.calcsize(layout))
        if not self._info(fd, kind, data, len(data)):
            raise OSError()
        return struct.unpack(layout, data.raw)

    def metadata(self, fd):
        volume, identity = self._get(fd, 18, "<Q16s")  # FileIdInfo
        _, _, updated, changed, attributes = self._get(fd, 0, "<qqqqI4x")
        tag_attributes, tag = self._get(fd, 9, "<II")  # FileAttributeTagInfo
        _, size, links, pending, directory = self._get(fd, 1, "<qqIBB2x")
        # Reject reparse points, device objects, offline and recall attributes.
        prohibited = 0x00441440
        if (
            self._type(fd) != 1
            or not volume
            or not any(identity)
            or pending
            or size < 0
            or (attributes | tag_attributes) & prohibited
            or tag
            or bool(attributes & 0x10) != bool(directory)
        ):
            raise OSError()
        # A read-capable file open can itself move NTFS ChangeTime via last
        # access updates. Data handles deny write sharing; compare identity,
        # link count, size and last-write time without treating access as drift.
        return (
            volume,
            identity,
            bool(directory),
            size,
            links,
            updated,
            (changed if directory else 0),
        )

    def names(self, fd):
        data = ct.create_string_buffer(4096)
        first = True
        while True:
            io = _IoStatus()
            status = (
                self._query(
                    fd,
                    None,
                    None,
                    None,
                    ct.byref(io),
                    data,
                    len(data),
                    1,
                    True,
                    None,
                    first,  # FileDirectoryInformation, one entry
                )
                & 0xFFFFFFFF
            )
            # NO_SUCH_FILE is an empty search only on the initial query.
            if status == 0x80000006 or (first and status == 0xC000000F):
                return
            first = False
            if status or not 64 <= io.information <= len(data):
                raise OSError()
            length = struct.unpack_from("<I", data, 60)[0]
            if length == 0 or length % 2 or length > io.information - 64:
                raise OSError()
            name = data[64 : 64 + length].decode("utf-16-le")
            if name not in (".", ".."):
                yield name

    def read(self, fd, size):
        data = ct.create_string_buffer(size)
        count = wt.DWORD()
        if not self._read(fd, data, size, ct.byref(count), None):
            raise OSError()
        return data[: count.value]
