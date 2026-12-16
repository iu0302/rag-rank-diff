package io.github.iu0302.rankdiff;

import static org.junit.jupiter.api.Assertions.*;

import java.util.Map;
import org.junit.jupiter.api.Test;
import org.springframework.boot.autoconfigure.EnableAutoConfiguration;
import org.springframework.context.annotation.AnnotationConfigApplicationContext;
import org.springframework.context.annotation.Configuration;
import org.springframework.core.env.MapPropertySource;

class BootTest {
    @Configuration(proxyBeanMethods = false)
    @EnableAutoConfiguration
    static class Application {}

    private AnnotationConfigApplicationContext context(Map<String, Object> properties) {
        var context = new AnnotationConfigApplicationContext();
        context.getEnvironment().getPropertySources().addFirst(new MapPropertySource("test", properties));
        context.register(Application.class);
        return context;
    }

    @Test
    void disabledByDefault() {
        try (var app = context(Map.of())) {
            app.refresh();
            assertTrue(app.getBeansOfType(SpringAiAdapter.class).isEmpty());
            assertTrue(app.getBeansOfType(LangChain4jAdapter.class).isEmpty());
        }
    }

    @Test
    void bootDiscoversBothAdaptersWithCustomKey() {
        try (var app = context(Map.of("rankdiff.enabled", "true", "rankdiff.id-key", "source_id"))) {
            app.refresh();
            assertEquals("source_id", app.getBean(SpringAiAdapter.class).idKey());
            assertEquals("source_id", app.getBean(LangChain4jAdapter.class).idKey());
        }
    }

    @Test
    void springOnlyApplication() {
        verifySingleAdapter("dev.langchain4j.", SpringAiAdapter.class, LangChain4jAdapter.class);
    }

    @Test
    void langChainOnlyApplication() {
        verifySingleAdapter("org.springframework.ai.", LangChain4jAdapter.class, SpringAiAdapter.class);
    }

    private void verifySingleAdapter(String excluded, Class<?> present, Class<?> absent) {
        try (var app = context(Map.of("rankdiff.enabled", "true"))) {
            app.setClassLoader(new ClassLoader(getClass().getClassLoader()) {
                @Override
                protected Class<?> loadClass(String name, boolean resolve) throws ClassNotFoundException {
                    if (name.startsWith(excluded)) {
                        throw new ClassNotFoundException(name);
                    }
                    return super.loadClass(name, resolve);
                }
            });
            app.refresh();
            assertEquals(1, app.getBeansOfType(present).size());
            assertTrue(app.getBeansOfType(absent).isEmpty());
        }
    }

    @Test
    void customAdapterTakesPrecedence() {
        try (var app = context(Map.of("rankdiff.enabled", "true"))) {
            var custom = new SpringAiAdapter("custom_key");
            app.registerBean(SpringAiAdapter.class, () -> custom);
            app.refresh();
            assertSame(custom, app.getBean(SpringAiAdapter.class));
            assertEquals("document_id", app.getBean(LangChain4jAdapter.class).idKey());
        }
    }
}
