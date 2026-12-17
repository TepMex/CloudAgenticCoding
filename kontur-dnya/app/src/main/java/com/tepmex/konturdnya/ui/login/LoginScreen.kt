package com.tepmex.konturdnya.ui.login

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import com.tepmex.konturdnya.data.KonturRepository

enum class LoginStep {
    Credentials,
    SmsCode,
}

data class LoginUiState(
    val step: LoginStep = LoginStep.Credentials,
    val username: String = "",
    val password: String = "",
    val region: String = KonturRepository.defaultRegion,
    val smsCode: String = "",
    val maskedPhone: String = "",
    val busy: Boolean = false,
    val waitingBrowser: Boolean = false,
    val showPasswordForm: Boolean = false,
    val statusMessage: String? = null,
    val error: String? = null,
)

@Composable
fun LoginScreen(
    state: LoginUiState,
    onUsernameChange: (String) -> Unit,
    onPasswordChange: (String) -> Unit,
    onRegionChange: (String) -> Unit,
    onSmsCodeChange: (String) -> Unit,
    onSignInBrowser: () -> Unit,
    onSignInWebView: () -> Unit,
    onCancelBrowser: () -> Unit,
    onTogglePasswordForm: () -> Unit,
    onSubmitCredentials: () -> Unit,
    onSubmitSms: () -> Unit,
    onBackToCredentials: () -> Unit,
    modifier: Modifier = Modifier,
) {
    Box(
        modifier = modifier
            .fillMaxSize()
            .background(
                Brush.verticalGradient(
                    listOf(
                        MaterialTheme.colorScheme.background,
                        MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.55f),
                        MaterialTheme.colorScheme.background,
                    ),
                ),
            ),
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 24.dp, vertical = 48.dp),
            verticalArrangement = Arrangement.Center,
        ) {
            Text(
                text = "Контур дня",
                style = MaterialTheme.typography.displayLarge,
                color = MaterialTheme.colorScheme.primary,
            )
            Spacer(Modifier.height(8.dp))
            Text(
                text = "Журнал первых 16 часов после пробуждения. Время берётся из Mi Fitness.",
                style = MaterialTheme.typography.bodyLarge,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Spacer(Modifier.height(32.dp))

            AnimatedVisibility(visible = state.step == LoginStep.Credentials, enter = fadeIn(), exit = fadeOut()) {
                Column {
                    Text("Регион", style = MaterialTheme.typography.labelLarge)
                    Spacer(Modifier.height(6.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        KonturRepository.regions.forEach { r ->
                            FilterChip(
                                selected = state.region == r,
                                onClick = { onRegionChange(r) },
                                enabled = !state.busy,
                                label = { Text(r) },
                            )
                        }
                    }
                    Spacer(Modifier.height(20.dp))
                    Button(
                        onClick = onSignInBrowser,
                        enabled = !state.busy,
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Text("Войти через браузер")
                    }
                    Spacer(Modifier.height(10.dp))
                    OutlinedButton(
                        onClick = onSignInWebView,
                        enabled = !state.busy,
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Text("Войти во встроенном браузере")
                    }
                    Spacer(Modifier.height(8.dp))
                    Text(
                        text = "Аккаунт Xiaomi открывается в браузере. Если вы уже вошли, подтвердите и вернитесь сюда.",
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )

                    if (state.waitingBrowser) {
                        Spacer(Modifier.height(16.dp))
                        Text(
                            text = state.statusMessage ?: "Ждём вход Xiaomi…",
                            style = MaterialTheme.typography.bodyLarge,
                        )
                        Spacer(Modifier.height(8.dp))
                        TextButton(onClick = onCancelBrowser, enabled = state.waitingBrowser) {
                            Text("Отмена")
                        }
                    }

                    Spacer(Modifier.height(16.dp))
                    TextButton(
                        onClick = onTogglePasswordForm,
                        enabled = !state.busy || state.waitingBrowser.not(),
                    ) {
                        Text(if (state.showPasswordForm) "Скрыть вход по паролю" else "Войти по паролю")
                    }

                    AnimatedVisibility(visible = state.showPasswordForm) {
                        Column {
                            Spacer(Modifier.height(8.dp))
                            OutlinedTextField(
                                value = state.username,
                                onValueChange = onUsernameChange,
                                label = { Text("Аккаунт Xiaomi") },
                                singleLine = true,
                                modifier = Modifier.fillMaxWidth(),
                                enabled = !state.busy,
                            )
                            Spacer(Modifier.height(12.dp))
                            OutlinedTextField(
                                value = state.password,
                                onValueChange = onPasswordChange,
                                label = { Text("Пароль") },
                                singleLine = true,
                                visualTransformation = PasswordVisualTransformation(),
                                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
                                modifier = Modifier.fillMaxWidth(),
                                enabled = !state.busy,
                            )
                            Spacer(Modifier.height(20.dp))
                            Button(
                                onClick = onSubmitCredentials,
                                enabled = !state.busy &&
                                    state.username.isNotBlank() &&
                                    state.password.isNotBlank(),
                                modifier = Modifier.fillMaxWidth(),
                            ) {
                                Text("Войти")
                            }
                        }
                    }
                }
            }

            AnimatedVisibility(visible = state.step == LoginStep.SmsCode, enter = fadeIn(), exit = fadeOut()) {
                Column {
                    Text(
                        text = "Код из SMS отправлен на ${state.maskedPhone.ifBlank { "ваш телефон" }}",
                        style = MaterialTheme.typography.bodyLarge,
                    )
                    Spacer(Modifier.height(12.dp))
                    OutlinedTextField(
                        value = state.smsCode,
                        onValueChange = onSmsCodeChange,
                        label = { Text("Код из 6 цифр") },
                        singleLine = true,
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                        modifier = Modifier.fillMaxWidth(),
                        enabled = !state.busy,
                    )
                    Spacer(Modifier.height(20.dp))
                    Button(
                        onClick = onSubmitSms,
                        enabled = !state.busy && state.smsCode.length >= 4,
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Text("Подтвердить")
                    }
                    TextButton(onClick = onBackToCredentials, enabled = !state.busy) {
                        Text("Назад")
                    }
                }
            }

            if (state.busy) {
                Spacer(Modifier.height(16.dp))
                CircularProgressIndicator(modifier = Modifier.align(Alignment.CenterHorizontally))
            }
            state.error?.let {
                Spacer(Modifier.height(12.dp))
                Text(it, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodyMedium)
            }
            Spacer(Modifier.height(24.dp))
            Text(
                text = "Неофициальная синхронизация с облаком Xiaomi Fitness. Приложение не связано с Xiaomi.",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}
