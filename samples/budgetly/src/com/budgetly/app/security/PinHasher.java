package com.budgetly.app.security;

import android.util.Base64;

import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.security.SecureRandom;

import javax.crypto.SecretKeyFactory;
import javax.crypto.spec.PBEKeySpec;

/** Hashes the app PIN with PBKDF2 and a random salt, so the PIN itself is never stored. */
public final class PinHasher {
    private static final String ALGORITHM = "PBKDF2WithHmacSHA1";
    private static final int ITERATIONS = 12000;
    private static final int KEY_BITS = 256;

    private PinHasher() { }

    public static String newSalt() {
        byte[] salt = new byte[16];
        new SecureRandom().nextBytes(salt);
        return Base64.encodeToString(salt, Base64.NO_WRAP);
    }

    public static String hash(String pin, String saltB64) {
        try {
            PBEKeySpec spec = new PBEKeySpec(pin.toCharArray(), Base64.decode(saltB64, Base64.NO_WRAP), ITERATIONS, KEY_BITS);
            byte[] key = SecretKeyFactory.getInstance(ALGORITHM).generateSecret(spec).getEncoded();
            spec.clearPassword();
            return Base64.encodeToString(key, Base64.NO_WRAP);
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException("PBKDF2 not available", e);
        }
    }

    /** Constant-time comparison so the check does not leak how many characters matched. */
    public static boolean verify(String pin, String saltB64, String expectedHash) {
        byte[] a = hash(pin, saltB64).getBytes();
        byte[] b = expectedHash.getBytes();
        return MessageDigest.isEqual(a, b);
    }

    public static boolean isValidPin(String pin) {
        if (pin == null || pin.length() < 4 || pin.length() > 8) return false;
        for (int i = 0; i < pin.length(); i++) {
            if (!Character.isDigit(pin.charAt(i))) return false;
        }
        return true;
    }
}
