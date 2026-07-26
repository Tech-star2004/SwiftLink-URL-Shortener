BASE62 = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
OFFSET = 1000000000  # Offset to guarantee exactly 6-character strings

def encode(num: int) -> str:
    """
    Encodes an integer into a 6-character Base62 string using an offset.
    """
    # Apply offset to ensure number is in the 6-character range (62^5 <= num < 62^6)
    val = num + OFFSET
    
    arr = []
    base = len(BASE62)
    while val > 0:
        val, rem = divmod(val, base)
        arr.append(BASE62[rem])
    
    arr.reverse()
    encoded = "".join(arr)
    
    # Fallback padding to ensure exactly 6 characters if needed
    return encoded.rjust(6, BASE62[0])

def decode(s: str) -> int:
    """
    Decodes a Base62 string back into the original integer (subtracting the offset).
    """
    base = len(BASE62)
    num = 0
    for char in s:
        if char not in BASE62:
            raise ValueError(f"Invalid character '{char}' in Base62 string.")
        num = num * base + BASE62.index(char)
    
    return num - OFFSET
