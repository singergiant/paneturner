package io.github.singergiant.paneturner;

import java.net.Socket;

/** Test only: sends messages of a few sizes through the app's own Link and prints what the server answers. */
public class LinkProbe {
    public static void main(String[] a) throws Exception {
        try (Socket s = new Socket("127.0.0.1", Integer.parseInt(a[0]))) {
            s.setSoTimeout(5000);
            Link line = new Link(s.getInputStream(), s.getOutputStream(), a[1]);
            for (int n : new int[]{0, 1, 50000, 3}) { line.send(new byte[n], n); System.out.println(line.receiveInt()); }
        }
    }
}
