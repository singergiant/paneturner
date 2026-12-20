package io.github.singergiant.paneturner;

import java.io.*;
import java.security.*;
import javax.crypto.*;
import javax.crypto.spec.*;

/** The app's end of the encrypted line. The server's end, with the full description, is server/paneturner/link.py. */
final class Link {
    private static final int TAG = 16;
    private static final SecureRandom RANDOM = new SecureRandom();
    private final DataInputStream in;
    private final DataOutputStream out;
    private final SecretKeySpec up, down;
    private long sent, received;

    /** Greets the server. Returns only when the server has proved that it knows the key. */
    Link(InputStream i, OutputStream o, String key) throws IOException, GeneralSecurityException {
        in = new DataInputStream(i);
        out = new DataOutputStream(new BufferedOutputStream(o, 65536));
        byte[] hello = new byte[4], both = new byte[32], mine = new byte[16], proof = new byte[32];
        in.readFully(hello);
        if (!new String(hello, "US-ASCII").equals("PTN1")) throw new IOException("not a Paneturner server");
        in.readFully(both, 0, 16);
        RANDOM.nextBytes(mine);
        System.arraycopy(mine, 0, both, 16, 16);
        byte[] k = key.getBytes("UTF-8");
        out.write(mine); out.write(mac(k, "app", both)); out.flush();
        in.readFully(proof);
        if (!MessageDigest.isEqual(proof, mac(k, "server", both))) throw new IOException("the server does not know the key");
        up = new SecretKeySpec(mac(k, "up", both), "AES");
        down = new SecretKeySpec(mac(k, "down", both), "AES");
    }

    void send(byte[] plain, int length) throws IOException, GeneralSecurityException {
        byte[] size = size(length + TAG);
        byte[] sealed = cipher(Cipher.ENCRYPT_MODE, up, sent++, size).doFinal(plain, 0, length);
        out.write(size); out.write(sealed); out.flush();
    }

    int receiveInt() throws IOException, GeneralSecurityException {
        int n = in.readInt();
        if (n != 4 + TAG) throw new IOException("bad length");
        byte[] sealed = new byte[n];
        in.readFully(sealed);
        byte[] b = cipher(Cipher.DECRYPT_MODE, down, received++, size(n)).doFinal(sealed);
        return (b[0] & 255) << 24 | (b[1] & 255) << 16 | (b[2] & 255) << 8 | (b[3] & 255);
    }

    private static byte[] size(int n) { return new byte[]{(byte) (n >> 24), (byte) (n >> 16), (byte) (n >> 8), (byte) n}; }

    private static byte[] mac(byte[] key, String label, byte[] both) throws IOException, GeneralSecurityException {
        Mac m = Mac.getInstance("HmacSHA256");
        m.init(new SecretKeySpec(key, "HmacSHA256"));
        m.update(label.getBytes("US-ASCII"));
        return m.doFinal(both);
    }

    private static Cipher cipher(int mode, SecretKeySpec key, long number, byte[] aad) throws GeneralSecurityException {
        byte[] nonce = new byte[12];
        for (int i = 0; i < 8; i++) nonce[11 - i] = (byte) (number >>> (8 * i));
        Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
        c.init(mode, key, new GCMParameterSpec(TAG * 8, nonce));
        c.updateAAD(aad);
        return c;
    }
}
