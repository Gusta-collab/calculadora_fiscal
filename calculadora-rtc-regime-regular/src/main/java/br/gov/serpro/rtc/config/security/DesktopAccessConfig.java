package br.gov.serpro.rtc.config.security;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Set;

import jakarta.servlet.http.HttpServletResponse;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.boot.context.event.ApplicationReadyEvent;
import org.springframework.boot.web.servlet.FilterRegistrationBean;
import org.springframework.boot.web.servlet.context.ServletWebServerApplicationContext;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.context.event.EventListener;
import org.springframework.core.Ordered;

@Configuration
@ConditionalOnProperty(name = "fiscal.desktop.enabled", havingValue = "true")
public class DesktopAccessConfig {
    private static final String TOKEN_HEADER = "X-Fiscal-Session";
    private static final Set<String> CALCULATIONS = Set.of(
        "/calculadora/observabilidade/regime-geral",
        "/calculadora/observabilidade/simples-nacional"
    );

    @Bean
    FilterRegistrationBean<jakarta.servlet.Filter> desktopAccessFilter() {
        String secret = System.getenv("FISCAL_DESKTOP_TOKEN");
        if (secret == null || !secret.matches("[A-Za-z0-9_-]{43}")) {
            throw new IllegalStateException("Sessão desktop ausente ou inválida.");
        }
        byte[] expected = secret.getBytes(StandardCharsets.UTF_8);
        var registration = new FilterRegistrationBean<jakarta.servlet.Filter>();
        registration.setOrder(Ordered.HIGHEST_PRECEDENCE);
        registration.setFilter((request, response, chain) -> {
            var req = (jakarta.servlet.http.HttpServletRequest) request;
            var res = (HttpServletResponse) response;
            String provided = req.getHeader(TOKEN_HEADER);
            if (!"127.0.0.1".equals(req.getRemoteAddr()) || req.getHeader("Origin") != null
                    || provided == null || !MessageDigest.isEqual(expected, provided.getBytes(StandardCharsets.UTF_8))) {
                res.setStatus(HttpServletResponse.SC_FORBIDDEN);
                return;
            }
            String path = req.getRequestURI().substring(req.getContextPath().length());
            boolean calculation = "POST".equals(req.getMethod()) && CALCULATIONS.contains(path);
            boolean catalog = "GET".equals(req.getMethod()) && (path.equals("/versao")
                || path.equals("/calculadora/dados-abertos/versao")
                || path.matches("/calculadora/dados-abertos/classificacoes-tributarias/cbs-ibs/class-trib/[0-9]{6}")
                || path.equals("/calculadora/simples-nacional/atividades"));
            if (!calculation && !catalog) {
                res.setStatus(HttpServletResponse.SC_NOT_FOUND);
                return;
            }
            res.setHeader("Cache-Control", "no-store");
            chain.doFilter(request, response);
        });
        return registration;
    }

    @EventListener
    void desktopReady(ApplicationReadyEvent event) {
        var context = (ServletWebServerApplicationContext) event.getApplicationContext();
        Thread owner = new Thread(() -> {
            try {
                while (System.in.read() != -1) {
                    // O pipe permanece aberto durante a sessão desktop.
                }
            } catch (IOException ignored) {
                // O fechamento do pipe também encerra o processo.
            }
            System.exit(0);
        }, "fiscal-desktop-owner");
        owner.setDaemon(true);
        owner.start();
        System.out.println("FISCAL_DESKTOP_READY " + context.getWebServer().getPort());
        System.out.flush();
    }
}
