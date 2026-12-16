package io.github.iu0302.rankdiff;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.autoconfigure.AutoConfiguration;
import org.springframework.boot.autoconfigure.condition.ConditionalOnClass;
import org.springframework.boot.autoconfigure.condition.ConditionalOnMissingBean;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.context.annotation.Bean;

/** Registers only adapters for frameworks already present in an opted-in application. */
@AutoConfiguration
@ConditionalOnProperty(prefix = "rankdiff", name = "enabled", havingValue = "true")
public class RankDiffAutoConfiguration {
    @Bean
    @ConditionalOnClass(name = "org.springframework.ai.document.Document")
    @ConditionalOnMissingBean
    SpringAiAdapter springAiAdapter(@Value("${rankdiff.id-key:document_id}") String idKey) {
        return new SpringAiAdapter(idKey);
    }

    @Bean
    @ConditionalOnClass(name = "dev.langchain4j.rag.content.Content")
    @ConditionalOnMissingBean
    LangChain4jAdapter langChain4jAdapter(@Value("${rankdiff.id-key:document_id}") String idKey) {
        return new LangChain4jAdapter(idKey);
    }
}
